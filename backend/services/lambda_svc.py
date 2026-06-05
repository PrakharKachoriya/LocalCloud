import os
import subprocess
import tempfile
import threading
from pathlib import Path
from datetime import datetime

from models.database import (
    LambdaFunction, LambdaInvocation, ActivityLog, gen_id, SessionLocal
)

BASE_DIR = Path(__file__).parent.parent.parent
LAMBDA_DIR = BASE_DIR / "data" / "lambda"
LAMBDA_DIR.mkdir(parents=True, exist_ok=True)

# When running containerised, HOST_DATA_DIR tells us the host-side path
# that the Docker daemon can bind-mount (container path ≠ host path).
_HOST_DATA = os.environ.get("HOST_DATA_DIR")
def _host_path(p: Path) -> str:
    """Return the path Docker's daemon should use for a bind-mount."""
    if _HOST_DATA:
        rel = p.relative_to(BASE_DIR / "data")
        return str(Path(_HOST_DATA) / rel)
    return str(p)

RUNTIMES = {
    "python3.11": {
        "image": "python:3.11-slim",
        "cmd": ["python", "/handler/handler.py"],
        "file": "handler.py",
        "icon": "🐍",
        "label": "Python 3.11",
        "default_code": 'print("Hello from Lambda!")\nprint("This is serverless!")',
    },
    "python3.9": {
        "image": "python:3.9-slim",
        "cmd": ["python", "/handler/handler.py"],
        "file": "handler.py",
        "icon": "🐍",
        "label": "Python 3.9",
        "default_code": 'print("Hello from Lambda!")\nprint("This is serverless!")',
    },
    "nodejs18": {
        "image": "node:18-alpine",
        "cmd": ["node", "/handler/handler.js"],
        "file": "handler.js",
        "icon": "💚",
        "label": "Node.js 18",
        "default_code": 'console.log("Hello from Lambda!");\nconsole.log("This is serverless!");',
    },
    "bash": {
        "image": "alpine:3.19",
        "cmd": ["sh", "/handler/handler.sh"],
        "file": "handler.sh",
        "icon": "🖥️",
        "label": "Bash/Shell",
        "default_code": 'echo "Hello from Lambda!"\necho "This is serverless!"',
    },
}


def create_function(db, name, runtime, code, description="", timeout=30, memory_mb=128, env_vars=None):
    if runtime not in RUNTIMES:
        raise ValueError(f"Unknown runtime: {runtime}")
    fn = LambdaFunction(
        id=gen_id("fn"),
        name=name,
        runtime=runtime,
        code=code,
        description=description,
        timeout=timeout,
        memory_mb=memory_mb,
        env_vars=env_vars or {},
        status="active",
    )
    db.add(fn)
    db.commit()
    db.refresh(fn)
    db.add(ActivityLog(
        service="Lambda", action="CreateFunction", resource_id=fn.id,
        resource_name=name, status="success",
        message=f"runtime={runtime} timeout={timeout}s memory={memory_mb}MB"
    ))
    db.commit()
    return fn


def update_function_code(db, fn_id, code):
    fn = db.query(LambdaFunction).filter(LambdaFunction.id == fn_id).first()
    if not fn:
        raise ValueError("Function not found")
    fn.code = code
    fn.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(fn)
    return fn


def delete_function(db, fn_id):
    fn = db.query(LambdaFunction).filter(LambdaFunction.id == fn_id).first()
    if not fn:
        return False
    db.query(LambdaInvocation).filter(LambdaInvocation.function_id == fn_id).delete()
    db.delete(fn)
    db.commit()
    return True


def _run_invocation(fn_id: str, inv_id: int):
    """Actual Docker execution — runs in a background thread."""
    db = SessionLocal()
    try:
        fn = db.query(LambdaFunction).filter(LambdaFunction.id == fn_id).first()
        inv = db.query(LambdaInvocation).filter(LambdaInvocation.id == inv_id).first()
        if not fn or not inv:
            return

        runtime_info = RUNTIMES.get(fn.runtime)
        if not runtime_info:
            inv.status = "error"
            inv.logs = f"Unknown runtime: {fn.runtime}"
            db.commit()
            return

        image = runtime_info["image"]
        cmd = runtime_info["cmd"]
        handler_file = runtime_info["file"]
        memory_mb = fn.memory_mb
        timeout = fn.timeout

        # Build env args for docker
        env_args = []
        for k, v in (fn.env_vars or {}).items():
            env_args += ["-e", f"{k}={v}"]

        start_ms = datetime.utcnow().timestamp() * 1000

        # Use a named dir under data/lambda/ — tmpfs (/tmp) can't be bind-mounted by Docker
        workdir = LAMBDA_DIR / f"inv-{inv_id}"
        workdir.mkdir(parents=True, exist_ok=True)
        try:
            handler_path = workdir / handler_file
            handler_path.write_text(fn.code)

            docker_cmd = [
                "docker", "run", "--rm",
                f"--memory={memory_mb}m",
                "--cpus=0.5",
                f"--name=lc-lambda-{inv_id}",
                "-v", f"{_host_path(workdir)}:/handler:ro",
            ] + env_args + [image] + cmd

            try:
                result = subprocess.run(
                    docker_cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout + 5,
                )
                duration_ms = int(datetime.utcnow().timestamp() * 1000 - start_ms)
                stdout = result.stdout or ""
                stderr = result.stderr or ""
                logs = stdout
                if stderr:
                    logs += f"\n[stderr]\n{stderr}"
                exit_code = result.returncode

                if exit_code == 0:
                    status = "success"
                else:
                    status = "error"

                inv.status = status
                inv.logs = logs.strip()
                inv.duration_ms = duration_ms
                inv.exit_code = exit_code

            except subprocess.TimeoutExpired:
                duration_ms = int(datetime.utcnow().timestamp() * 1000 - start_ms)
                inv.status = "timeout"
                inv.logs = f"[Timeout] Function exceeded {timeout}s limit"
                inv.duration_ms = duration_ms
                inv.exit_code = None
                # Try to kill the container
                try:
                    subprocess.run(
                        ["docker", "rm", "-f", f"lc-lambda-{inv_id}"],
                        capture_output=True, timeout=5
                    )
                except Exception:
                    pass

            except Exception as e:
                duration_ms = int(datetime.utcnow().timestamp() * 1000 - start_ms)
                inv.status = "error"
                inv.logs = f"[Execution error] {e}"
                inv.duration_ms = duration_ms
                inv.exit_code = None
        finally:
            import shutil
            shutil.rmtree(workdir, ignore_errors=True)

        fn.invocation_count = (fn.invocation_count or 0) + 1
        db.commit()

        db.add(ActivityLog(
            service="Lambda", action="InvokeFunction", resource_id=fn.id,
            resource_name=fn.name, status=inv.status,
            message=f"invocation_id={inv_id} duration={inv.duration_ms}ms exit_code={inv.exit_code}"
        ))
        db.commit()

    except Exception as e:
        try:
            inv = db.query(LambdaInvocation).filter(LambdaInvocation.id == inv_id).first()
            if inv:
                inv.status = "error"
                inv.logs = f"[Internal error] {e}"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


def invoke_function(fn_id: str, inv_id: int):
    """Launch invocation in a daemon thread."""
    t = threading.Thread(target=_run_invocation, args=(fn_id, inv_id), daemon=True)
    t.start()


def get_invocations(db, fn_id, limit=20):
    return (
        db.query(LambdaInvocation)
        .filter(LambdaInvocation.function_id == fn_id)
        .order_by(LambdaInvocation.invoked_at.desc())
        .limit(limit)
        .all()
    )
