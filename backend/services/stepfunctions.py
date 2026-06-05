import json
import time
import threading
import shutil
import subprocess
import uuid
from datetime import datetime
from pathlib import Path
from models.database import SFStateMachine, SFExecution, ActivityLog, gen_id, SessionLocal

BASE_DIR = Path(__file__).parent.parent.parent
SF_DIR = BASE_DIR / "data" / "sf"
SF_DIR.mkdir(parents=True, exist_ok=True)


def create_state_machine(db, name, definition):
    if db.query(SFStateMachine).filter(SFStateMachine.name == name).first():
        raise ValueError(f"State machine '{name}' already exists")
    # Validate JSON
    try:
        parsed = json.loads(definition) if isinstance(definition, str) else definition
        if "States" not in parsed:
            raise ValueError("Definition must have 'States'")
        if "StartAt" not in parsed:
            raise ValueError("Definition must have 'StartAt'")
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON: {e}")

    sm = SFStateMachine(
        id=gen_id("sf"),
        name=name,
        definition=definition if isinstance(definition, str) else json.dumps(definition, indent=2),
        status="ACTIVE",
    )
    db.add(sm)
    db.add(ActivityLog(service="StepFunctions", action="CreateStateMachine", resource_id=sm.id,
                       resource_name=name, status="success", message=""))
    db.commit()
    db.refresh(sm)
    return sm


def delete_state_machine(db, sm_id):
    sm = db.query(SFStateMachine).filter(SFStateMachine.id == sm_id).first()
    if not sm:
        return False
    # Abort running executions
    running = db.query(SFExecution).filter(
        SFExecution.state_machine_id == sm_id,
        SFExecution.status == "RUNNING"
    ).all()
    for ex in running:
        ex.status = "ABORTED"
        ex.stopped_at = datetime.utcnow()
    db.add(ActivityLog(service="StepFunctions", action="DeleteStateMachine", resource_id=sm_id,
                       resource_name=sm.name, status="success", message=""))
    db.delete(sm)
    db.commit()
    return True


def start_execution(db, sm_id, input_json="{}"):
    sm = db.query(SFStateMachine).filter(SFStateMachine.id == sm_id).first()
    if not sm:
        raise ValueError("State machine not found")
    ex = SFExecution(
        id=gen_id("exec"),
        state_machine_id=sm_id,
        status="RUNNING",
        input_json=input_json if isinstance(input_json, str) else json.dumps(input_json),
        execution_log="",
    )
    db.add(ex)
    db.add(ActivityLog(service="StepFunctions", action="StartExecution", resource_id=ex.id,
                       resource_name=sm.name, status="success", message=""))
    db.commit()
    db.refresh(ex)
    threading.Thread(target=_execute, args=(ex.id,), daemon=True).start()
    return ex


def stop_execution(db, exec_id):
    ex = db.query(SFExecution).filter(SFExecution.id == exec_id).first()
    if not ex:
        return False
    ex.status = "ABORTED"
    ex.stopped_at = datetime.utcnow()
    db.commit()
    return True


def list_executions(db, sm_id, limit=20):
    return db.query(SFExecution).filter(SFExecution.state_machine_id == sm_id)\
              .order_by(SFExecution.started_at.desc()).limit(limit).all()


def _eval_condition(condition, data):
    """Evaluate a single Choice rule condition."""
    var_path = condition.get("Variable", "")
    key = var_path.lstrip("$.").replace("$.", ".")
    # Simple top-level key lookup
    val = data.get(key) if isinstance(data, dict) else None

    if "StringEquals" in condition:
        return str(val) == str(condition["StringEquals"])
    if "StringMatches" in condition:
        import fnmatch
        return fnmatch.fnmatch(str(val), condition["StringMatches"])
    if "NumericEquals" in condition:
        try:
            return float(val) == float(condition["NumericEquals"])
        except (TypeError, ValueError):
            return False
    if "NumericGreaterThan" in condition:
        try:
            return float(val) > float(condition["NumericGreaterThan"])
        except (TypeError, ValueError):
            return False
    if "NumericLessThan" in condition:
        try:
            return float(val) < float(condition["NumericLessThan"])
        except (TypeError, ValueError):
            return False
    if "BooleanEquals" in condition:
        return bool(val) == bool(condition["BooleanEquals"])
    if "IsNull" in condition:
        return (val is None) == bool(condition["IsNull"])
    return False


def _invoke_lambda_sync(fn_id, data):
    """Invoke Lambda synchronously and return stdout as parsed JSON or string."""
    from services.lambda_svc import RUNTIMES, LAMBDA_DIR
    from models.database import LambdaFunction, SessionLocal as _SL
    _db = _SL()
    try:
        fn = _db.query(LambdaFunction).filter(LambdaFunction.id == fn_id).first()
        if not fn:
            return {"error": f"Lambda '{fn_id}' not found"}
        runtime_info = RUNTIMES.get(fn.runtime)
        if not runtime_info:
            return {"error": "Unknown runtime"}

        inv_id = f"sf-{uuid.uuid4().hex[:8]}"
        workdir = LAMBDA_DIR / inv_id
        workdir.mkdir(parents=True, exist_ok=True)
        try:
            (workdir / runtime_info["file"]).write_text(fn.code)
            env_args = ["-e", f"SF_INPUT={json.dumps(data)}"]
            for k, v in (fn.env_vars or {}).items():
                env_args += ["-e", f"{k}={v}"]
            cmd = ["docker", "run", "--rm",
                   f"--memory={fn.memory_mb}m", "--cpus=0.5",
                   f"--name=lc-sf-{inv_id}",
                   "-v", f"{workdir}:/handler:ro",
                   ] + env_args + [runtime_info["image"]] + runtime_info["cmd"]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=fn.timeout + 5)
            stdout = (result.stdout or "").strip()
            try:
                return json.loads(stdout)
            except json.JSONDecodeError:
                return {"output": stdout, "exit_code": result.returncode}
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
    finally:
        _db.close()


def _execute(execution_id):
    db = SessionLocal()
    log_lines = []

    def _log(msg):
        log_lines.append(f"[{datetime.utcnow().strftime('%H:%M:%S')}] {msg}")

    try:
        ex = db.query(SFExecution).filter(SFExecution.id == execution_id).first()
        sm = db.query(SFStateMachine).filter(SFStateMachine.id == ex.state_machine_id).first()
        if not ex or not sm:
            return

        definition = json.loads(sm.definition)
        states = definition["States"]
        current_name = definition["StartAt"]
        data = json.loads(ex.input_json) if ex.input_json else {}

        _log(f"Execution started — input: {json.dumps(data)[:100]}")

        max_states = 100  # prevent infinite loops
        step = 0

        while step < max_states:
            # Check if aborted externally
            db.refresh(ex)
            if ex.status == "ABORTED":
                _log("Execution aborted")
                break

            if current_name not in states:
                _log(f"ERROR: State '{current_name}' not found")
                ex.status = "FAILED"
                break

            state = states[current_name]
            state_type = state.get("Type", "Pass")
            ex.current_state = current_name
            ex.execution_log = "\n".join(log_lines)
            db.commit()

            _log(f"→ [{state_type}] {current_name}")

            # ── Task ──────────────────────────────────────────────────────────
            if state_type == "Task":
                resource = state.get("Resource", "")
                _log(f"  Invoking Lambda: {resource}")
                result = _invoke_lambda_sync(resource, data)
                _log(f"  Output: {json.dumps(result)[:150]}")
                # ResultPath defaults to $ (replaces entire input)
                result_path = state.get("ResultPath", "$")
                if result_path == "$":
                    data = result
                elif result_path and result_path.startswith("$."):
                    key = result_path[2:]
                    if isinstance(data, dict):
                        data[key] = result

            # ── Pass ──────────────────────────────────────────────────────────
            elif state_type == "Pass":
                if "Result" in state:
                    result_path = state.get("ResultPath", "$")
                    if result_path == "$":
                        data = state["Result"]
                    elif result_path and result_path.startswith("$.") and isinstance(data, dict):
                        data[result_path[2:]] = state["Result"]
                _log(f"  Pass-through: {json.dumps(data)[:80]}")

            # ── Wait ──────────────────────────────────────────────────────────
            elif state_type == "Wait":
                seconds = min(state.get("Seconds", 1), 30)  # cap at 30s
                _log(f"  Waiting {seconds}s…")
                time.sleep(seconds)

            # ── Choice ────────────────────────────────────────────────────────
            elif state_type == "Choice":
                matched_next = None
                for choice in state.get("Choices", []):
                    if _eval_condition(choice, data):
                        matched_next = choice.get("Next")
                        _log(f"  Choice matched → {matched_next}")
                        break
                if not matched_next:
                    matched_next = state.get("Default")
                    _log(f"  Choice default → {matched_next}")
                if matched_next:
                    current_name = matched_next
                    step += 1
                    continue
                else:
                    _log("  Choice: no match, no default → FAILED")
                    ex.status = "FAILED"
                    break

            # ── Parallel ──────────────────────────────────────────────────────
            elif state_type == "Parallel":
                results = []
                for branch in state.get("Branches", []):
                    branch_result = _run_branch(branch, data)
                    results.append(branch_result)
                data = results
                _log(f"  Parallel: {len(results)} branches completed")

            # ── Map ───────────────────────────────────────────────────────────
            elif state_type == "Map":
                items_path = state.get("ItemsPath", "$")
                items = data if items_path == "$" else (data.get(items_path.lstrip("$.")) if isinstance(data, dict) else [])
                if not isinstance(items, list):
                    items = [items]
                iterator = state.get("Iterator", {})
                results = [_run_branch(iterator, item) for item in items]
                data = results
                _log(f"  Map: processed {len(results)} items")

            # ── Succeed ───────────────────────────────────────────────────────
            elif state_type == "Succeed":
                ex.status = "SUCCEEDED"
                ex.output_json = json.dumps(data)
                _log("Execution SUCCEEDED")
                break

            # ── Fail ──────────────────────────────────────────────────────────
            elif state_type == "Fail":
                ex.status = "FAILED"
                _log(f"Execution FAILED: {state.get('Cause', 'No cause')} ({state.get('Error', '')})")
                break

            # Advance to next state
            if state.get("End"):
                ex.status = "SUCCEEDED"
                ex.output_json = json.dumps(data)
                _log("Execution SUCCEEDED (End state)")
                break
            elif "Next" in state:
                current_name = state["Next"]
            else:
                ex.status = "SUCCEEDED"
                ex.output_json = json.dumps(data)
                _log("Execution SUCCEEDED (no Next)")
                break
            step += 1

        if step >= max_states:
            ex.status = "FAILED"
            _log("ERROR: Max state transitions exceeded (possible infinite loop)")

        if ex.status == "RUNNING":
            ex.status = "SUCCEEDED"
            ex.output_json = json.dumps(data)

    except Exception as e:
        _log(f"INTERNAL ERROR: {e}")
        try:
            ex.status = "FAILED"
        except Exception:
            pass

    finally:
        try:
            ex.execution_log = "\n".join(log_lines)
            ex.stopped_at = datetime.utcnow()
            db.commit()
        except Exception:
            pass
        db.close()


def _run_branch(branch_def, input_data):
    """Run a nested state machine branch synchronously, return output."""
    states = branch_def.get("States", {})
    current = branch_def.get("StartAt")
    data = input_data
    for _ in range(50):
        if not current or current not in states:
            break
        state = states[current]
        st = state.get("Type", "Pass")
        if st == "Task":
            data = _invoke_lambda_sync(state.get("Resource", ""), data)
        elif st == "Pass" and "Result" in state:
            data = state["Result"]
        elif st in ("Succeed", "Fail"):
            break
        if state.get("End"):
            break
        current = state.get("Next")
    return data


def list_state_machines(db):
    return db.query(SFStateMachine).order_by(SFStateMachine.created_at.desc()).all()
