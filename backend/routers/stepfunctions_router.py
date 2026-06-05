from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, SFStateMachine, SFExecution
from services.stepfunctions import (
    create_state_machine, delete_state_machine,
    start_execution, stop_execution, list_executions,
)
from templates_config import templates

router = APIRouter()


class CreateSMReq(BaseModel):
    name: str
    definition: str


class StartExecReq(BaseModel):
    input_json: Optional[str] = "{}"


@router.get("/")
async def sf_page(request: Request, db: Session = Depends(get_db)):
    sms = db.query(SFStateMachine).order_by(SFStateMachine.created_at.desc()).all()
    sm_data = []
    for sm in sms:
        executions = list_executions(db, sm.id, limit=5)
        running = sum(1 for e in executions if e.status == "RUNNING")
        sm_data.append({"sm": sm, "executions": executions, "running": running})
    return templates.TemplateResponse(request, "stepfunctions.html", {
        "sm_data": sm_data, "page": "stepfunctions"
    })


@router.get("/{sm_id}")
async def sf_detail(request: Request, sm_id: str, db: Session = Depends(get_db)):
    sm = db.query(SFStateMachine).filter(SFStateMachine.id == sm_id).first()
    if not sm:
        raise HTTPException(status_code=404, detail="State machine not found")
    executions = list_executions(db, sm_id, limit=20)
    return templates.TemplateResponse(request, "stepfunctions_detail.html", {
        "sm": sm, "executions": executions, "page": "stepfunctions"
    })


@router.get("/executions/{exec_id}")
async def sf_execution_detail(request: Request, exec_id: str, db: Session = Depends(get_db)):
    ex = db.query(SFExecution).filter(SFExecution.id == exec_id).first()
    if not ex:
        raise HTTPException(status_code=404, detail="Execution not found")
    sm = db.query(SFStateMachine).filter(SFStateMachine.id == ex.state_machine_id).first()
    return templates.TemplateResponse(request, "stepfunctions_execution.html", {
        "execution": ex, "sm": sm, "page": "stepfunctions"
    })


@router.post("/api/state-machines")
async def api_create_sm(req: CreateSMReq, db: Session = Depends(get_db)):
    try:
        sm = create_state_machine(db, req.name, req.definition)
        return {"success": True, "state_machine_id": sm.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/state-machines/{sm_id}")
async def api_delete_sm(sm_id: str, db: Session = Depends(get_db)):
    if not delete_state_machine(db, sm_id):
        raise HTTPException(status_code=404, detail="State machine not found")
    return {"success": True}


@router.post("/api/state-machines/{sm_id}/executions")
async def api_start_exec(sm_id: str, req: StartExecReq, db: Session = Depends(get_db)):
    try:
        ex = start_execution(db, sm_id, req.input_json)
        return {"success": True, "execution_id": ex.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/executions/{exec_id}/stop")
async def api_stop_exec(exec_id: str, db: Session = Depends(get_db)):
    if not stop_execution(db, exec_id):
        raise HTTPException(status_code=404, detail="Execution not found")
    return {"success": True}


@router.get("/api/executions/{exec_id}")
async def api_exec_status(exec_id: str, db: Session = Depends(get_db)):
    ex = db.query(SFExecution).filter(SFExecution.id == exec_id).first()
    if not ex:
        raise HTTPException(status_code=404, detail="Execution not found")
    return {
        "id": ex.id, "status": ex.status, "current_state": ex.current_state,
        "output_json": ex.output_json, "execution_log": ex.execution_log,
        "started_at": ex.started_at.strftime("%H:%M:%S") if ex.started_at else "",
        "stopped_at": ex.stopped_at.strftime("%H:%M:%S") if ex.stopped_at else "",
    }


@router.get("/api/state-machines")
async def api_list_sms(db: Session = Depends(get_db)):
    from services.stepfunctions import list_state_machines
    sms = list_state_machines(db)
    return [{"id": s.id, "name": s.name, "status": s.status,
             "created_at": str(s.created_at)} for s in sms]
