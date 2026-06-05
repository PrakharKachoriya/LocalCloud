from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, EventBus, EventRule, EventTarget
from services.eventbridge import (
    create_bus, delete_bus, create_rule, delete_rule, toggle_rule,
    add_target, remove_target, put_event,
)
from templates_config import templates

router = APIRouter()


class CreateBusReq(BaseModel):
    name: str


class CreateRuleReq(BaseModel):
    name: str
    rule_type: str
    schedule_expression: Optional[str] = None
    event_pattern: Optional[str] = None
    description: Optional[str] = ""
    state: Optional[str] = "ENABLED"


class AddTargetReq(BaseModel):
    target_type: str
    target_id: str
    input_json: Optional[str] = None


class PutEventReq(BaseModel):
    source: str
    detail_type: str
    detail: Optional[str] = "{}"


@router.get("/")
async def eventbridge_page(request: Request, db: Session = Depends(get_db)):
    buses = db.query(EventBus).order_by(EventBus.created_at.desc()).all()
    bus_data = []
    for b in buses:
        rule_count = db.query(EventRule).filter(EventRule.bus_id == b.id).count()
        bus_data.append({"bus": b, "rule_count": rule_count})
    return templates.TemplateResponse(request, "eventbridge.html", {
        "bus_data": bus_data, "page": "eventbridge"
    })


@router.get("/{bus_id}")
async def eventbridge_detail(request: Request, bus_id: str, db: Session = Depends(get_db)):
    bus = db.query(EventBus).filter(EventBus.id == bus_id).first()
    if not bus:
        raise HTTPException(status_code=404, detail="Bus not found")
    rules = db.query(EventRule).filter(EventRule.bus_id == bus_id)\
              .order_by(EventRule.created_at.desc()).all()
    rule_data = []
    for r in rules:
        targets = db.query(EventTarget).filter(EventTarget.rule_id == r.id).all()
        rule_data.append({"rule": r, "targets": targets})
    return templates.TemplateResponse(request, "eventbridge_detail.html", {
        "bus": bus, "rule_data": rule_data, "page": "eventbridge"
    })


@router.post("/api/buses")
async def api_create_bus(req: CreateBusReq, db: Session = Depends(get_db)):
    try:
        b = create_bus(db, req.name)
        return {"success": True, "bus_id": b.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/buses/{bus_id}")
async def api_delete_bus(bus_id: str, db: Session = Depends(get_db)):
    if not delete_bus(db, bus_id):
        raise HTTPException(status_code=404, detail="Bus not found")
    return {"success": True}


@router.post("/api/buses/{bus_id}/rules")
async def api_create_rule(bus_id: str, req: CreateRuleReq, db: Session = Depends(get_db)):
    try:
        r = create_rule(db, bus_id, req.name, req.rule_type,
                        req.schedule_expression, req.event_pattern,
                        req.description, req.state)
        return {"success": True, "rule_id": r.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/rules/{rule_id}")
async def api_delete_rule(rule_id: str, db: Session = Depends(get_db)):
    if not delete_rule(db, rule_id):
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"success": True}


@router.post("/api/rules/{rule_id}/toggle")
async def api_toggle_rule(rule_id: str, db: Session = Depends(get_db)):
    new_state = toggle_rule(db, rule_id)
    if not new_state:
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"success": True, "state": new_state}


@router.post("/api/rules/{rule_id}/targets")
async def api_add_target(rule_id: str, req: AddTargetReq, db: Session = Depends(get_db)):
    try:
        t = add_target(db, rule_id, req.target_type, req.target_id, req.input_json)
        return {"success": True, "target_id": t.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/targets/{target_id}")
async def api_remove_target(target_id: str, db: Session = Depends(get_db)):
    if not remove_target(db, target_id):
        raise HTTPException(status_code=404, detail="Target not found")
    return {"success": True}


@router.post("/api/buses/{bus_id}/events")
async def api_put_event(bus_id: str, req: PutEventReq, db: Session = Depends(get_db)):
    try:
        result = put_event(db, bus_id, req.source, req.detail_type, req.detail)
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/buses")
async def api_list_buses(db: Session = Depends(get_db)):
    from services.eventbridge import list_buses
    buses = list_buses(db)
    return [{"id": b.id, "name": b.name, "created_at": str(b.created_at)} for b in buses]
