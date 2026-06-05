import re
import json
import uuid
import shutil
import subprocess
from pathlib import Path

import requests as _http

from models.database import APIGateway, APIRoute, LambdaFunction, ActivityLog, gen_id

BASE_DIR = Path(__file__).parent.parent.parent
APIGW_DIR = BASE_DIR / "data" / "apigw"
APIGW_DIR.mkdir(parents=True, exist_ok=True)


def create_api(db, name, description="", stage="prod"):
    if db.query(APIGateway).filter(APIGateway.name == name).first():
        raise ValueError(f"API '{name}' already exists")
    api = APIGateway(id=gen_id("apigw"), name=name, description=description or "", stage=stage)
    db.add(api)
    db.add(ActivityLog(service="APIGateway", action="CreateAPI", resource_id=api.id,
                       resource_name=name, status="success", message=f"stage={stage}"))
    db.commit()
    db.refresh(api)
    return api


def delete_api(db, api_id):
    api = db.query(APIGateway).filter(APIGateway.id == api_id).first()
    if not api:
        return False
    db.query(APIRoute).filter(APIRoute.api_id == api_id).delete()
    db.add(ActivityLog(service="APIGateway", action="DeleteAPI", resource_id=api_id,
                       resource_name=api.name, status="success", message=""))
    db.delete(api)
    db.commit()
    return True


def create_route(db, api_id, method, path, integration_type, integration_target):
    route = APIRoute(
        id=gen_id("route"),
        api_id=api_id,
        method=method.upper(),
        path=path if path.startswith("/") else "/" + path,
        integration_type=integration_type,
        integration_target=integration_target,
    )
    db.add(route)
    db.commit()
    db.refresh(route)
    return route


def delete_route(db, route_id):
    route = db.query(APIRoute).filter(APIRoute.id == route_id).first()
    if not route:
        return False
    db.delete(route)
    db.commit()
    return True


def list_routes(db, api_id):
    return db.query(APIRoute).filter(APIRoute.api_id == api_id).all()


def _path_matches(route_path, incoming):
    pattern = "^" + re.sub(r"\{[^}]+\}", r"([^/]+)", re.escape(route_path).replace(r"\{", "{").replace(r"\}", "}")) + "$"
    pattern = "^" + re.sub(r"\{[^}]+\}", r"([^/]+)", route_path) + "$"
    return bool(re.match(pattern, incoming))


def invoke_route(db, api_id, stage, method, path, body=None, headers=None):
    api = db.query(APIGateway).filter(APIGateway.id == api_id).first()
    if not api:
        return {"status_code": 404, "body": "API not found", "headers": {}}
    if api.stage != stage:
        return {"status_code": 404, "body": f"Stage '{stage}' not found", "headers": {}}

    norm_path = "/" + path.lstrip("/")
    routes = list_routes(db, api_id)
    matched = None
    for r in routes:
        mok = r.method == "ANY" or r.method == method.upper()
        pok = _path_matches(r.path, norm_path)
        if mok and pok:
            matched = r
            break

    if not matched:
        return {"status_code": 404, "body": "Route not found", "headers": {}}

    if matched.integration_type == "lambda":
        return _invoke_lambda(db, matched.integration_target, body)
    elif matched.integration_type == "http":
        return _invoke_http(matched.integration_target, method, body, headers)
    return {"status_code": 500, "body": "Unknown integration type", "headers": {}}


def _invoke_lambda(db, fn_id, body=None):
    from services.lambda_svc import RUNTIMES, LAMBDA_DIR, _host_path
    fn = db.query(LambdaFunction).filter(LambdaFunction.id == fn_id).first()
    if not fn:
        return {"status_code": 404, "body": f"Lambda '{fn_id}' not found", "headers": {}}

    runtime_info = RUNTIMES.get(fn.runtime)
    if not runtime_info:
        return {"status_code": 500, "body": "Unknown runtime", "headers": {}}

    inv_id = f"apigw-{uuid.uuid4().hex[:8]}"
    workdir = LAMBDA_DIR / inv_id
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        handler_path = workdir / runtime_info["file"]
        handler_path.write_text(fn.code)

        env_args = []
        if body:
            env_args += ["-e", f"EVENT_BODY={json.dumps(body) if isinstance(body, dict) else str(body)}"]
        for k, v in (fn.env_vars or {}).items():
            env_args += ["-e", f"{k}={v}"]

        cmd = ["docker", "run", "--rm",
               f"--memory={fn.memory_mb}m", "--cpus=0.5",
               f"--name=lc-apigw-{inv_id}",
               "-v", f"{_host_path(workdir)}:/handler:ro",
               ] + env_args + [runtime_info["image"]] + runtime_info["cmd"]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=fn.timeout + 5)
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        body_out = out + (f"\n[stderr]\n{err}" if err else "")
        return {
            "status_code": 200 if result.returncode == 0 else 500,
            "body": body_out,
            "headers": {"Content-Type": "text/plain"},
            "exit_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {"status_code": 504, "body": "Lambda timeout", "headers": {}}
    except Exception as e:
        return {"status_code": 500, "body": str(e), "headers": {}}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _invoke_http(url, method, body=None, headers=None):
    try:
        r = _http.request(method, url, json=body, headers=headers or {}, timeout=10)
        try:
            resp_body = json.dumps(r.json())
        except Exception:
            resp_body = r.text
        return {"status_code": r.status_code, "body": resp_body, "headers": dict(r.headers)}
    except Exception as e:
        return {"status_code": 502, "body": f"HTTP proxy error: {e}", "headers": {}}


def list_apis(db):
    from models.database import APIGateway
    return db.query(APIGateway).order_by(APIGateway.created_at.desc()).all()
