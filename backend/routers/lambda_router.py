from fastapi import APIRouter, Request, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, Dict

from models.database import get_db, LambdaFunction, LambdaInvocation
from services.lambda_svc import (
    create_function, update_function_code, delete_function,
    invoke_function, get_invocations, RUNTIMES,
)
from templates_config import templates

router = APIRouter()


class CreateFunctionReq(BaseModel):
    name: str
    runtime: str
    code: str
    description: Optional[str] = ""
    timeout: Optional[int] = 30
    memory_mb: Optional[int] = 128
    env_vars: Optional[Dict[str, str]] = {}


class UpdateCodeReq(BaseModel):
    code: str


class InvokeReq(BaseModel):
    payload: Optional[str] = None


class SendMessageReq(BaseModel):
    body: str


@router.get("/")
async def lambda_page(request: Request, db: Session = Depends(get_db)):
    functions = db.query(LambdaFunction).order_by(LambdaFunction.created_at.desc()).all()
    return templates.TemplateResponse(request, "lambda.html", {
        "functions": functions,
        "runtimes": RUNTIMES,
        "page": "lambda",
    })


@router.get("/{fn_id}")
async def lambda_detail(request: Request, fn_id: str, db: Session = Depends(get_db)):
    fn = db.query(LambdaFunction).filter(LambdaFunction.id == fn_id).first()
    if not fn:
        raise HTTPException(status_code=404, detail="Function not found")
    invocations = get_invocations(db, fn_id, limit=20)
    return templates.TemplateResponse(request, "lambda_detail.html", {
        "fn": fn,
        "runtimes": RUNTIMES,
        "invocations": invocations,
        "page": "lambda",
    })


@router.post("/api/functions")
async def api_create_function(req: CreateFunctionReq, db: Session = Depends(get_db)):
    try:
        fn = create_function(
            db, req.name, req.runtime, req.code,
            req.description, req.timeout, req.memory_mb, req.env_vars
        )
        return {"success": True, "function_id": fn.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/api/functions/{fn_id}/code")
async def api_update_code(fn_id: str, req: UpdateCodeReq, db: Session = Depends(get_db)):
    try:
        fn = update_function_code(db, fn_id, req.code)
        return {"success": True, "function_id": fn.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/functions/{fn_id}/invoke")
async def api_invoke(fn_id: str, req: InvokeReq, background_tasks: BackgroundTasks,
                     db: Session = Depends(get_db)):
    fn = db.query(LambdaFunction).filter(LambdaFunction.id == fn_id).first()
    if not fn:
        raise HTTPException(status_code=404, detail="Function not found")

    # Create invocation record immediately (status=running)
    inv = LambdaInvocation(function_id=fn_id, status="running")
    db.add(inv)
    db.commit()
    db.refresh(inv)
    inv_id = inv.id

    # Run actual execution in background thread
    background_tasks.add_task(invoke_function, fn_id, inv_id)

    return {"success": True, "invocation_id": inv_id}


@router.get("/api/functions/{fn_id}/invocations")
async def api_invocations(fn_id: str, db: Session = Depends(get_db)):
    invs = get_invocations(db, fn_id, limit=20)
    return [
        {
            "id": inv.id,
            "status": inv.status,
            "logs": inv.logs,
            "duration_ms": inv.duration_ms,
            "exit_code": inv.exit_code,
            "invoked_at": inv.invoked_at.strftime("%Y-%m-%d %H:%M:%S") if inv.invoked_at else "",
        }
        for inv in invs
    ]


@router.get("/api/invocations/{inv_id}")
async def api_invocation_status(inv_id: int, db: Session = Depends(get_db)):
    inv = db.query(LambdaInvocation).filter(LambdaInvocation.id == inv_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invocation not found")
    return {
        "id": inv.id,
        "status": inv.status,
        "logs": inv.logs,
        "duration_ms": inv.duration_ms,
        "exit_code": inv.exit_code,
        "invoked_at": inv.invoked_at.strftime("%Y-%m-%d %H:%M:%S") if inv.invoked_at else "",
    }


@router.delete("/api/functions/{fn_id}")
async def api_delete_function(fn_id: str, db: Session = Depends(get_db)):
    ok = delete_function(db, fn_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Function not found")
    return {"success": True}
