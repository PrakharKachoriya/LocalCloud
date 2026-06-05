from fastapi import APIRouter, Depends, Request, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import List

from models.database import get_db, LoadBalancer, Instance, VPC, SecurityGroup
from services.loadbalancer import create_lb, provision_lb_bg, delete_lb, update_lb_targets, get_lb_health
from templates_config import templates

router = APIRouter(tags=["loadbalancer"])


# ── HTML pages ────────────────────────────────────────────────────────────────

@router.get("")
async def lb_list_page(request: Request, db: Session = Depends(get_db)):
    lbs = db.query(LoadBalancer).order_by(LoadBalancer.created_at.desc()).all()
    instances = db.query(Instance).filter(Instance.status == "running").all()
    vpcs = db.query(VPC).all()
    return templates.TemplateResponse(request, "loadbalancer.html", {
        "lbs": lbs, "instances": instances, "vpcs": vpcs, "page": "loadbalancer"
    })


@router.get("/{lb_id}")
async def lb_detail_page(request: Request, lb_id: str, db: Session = Depends(get_db)):
    lb = db.query(LoadBalancer).filter(LoadBalancer.id == lb_id).first()
    if not lb:
        return templates.TemplateResponse(request, "404.html", {}, status_code=404)
    targets = db.query(Instance).filter(Instance.id.in_(lb.target_instance_ids or [])).all()
    running_instances = db.query(Instance).filter(Instance.status == "running").all()
    health = get_lb_health(lb)
    return templates.TemplateResponse(request, "lb_detail.html", {
        "lb": lb, "targets": targets, "running_instances": running_instances,
        "health": health, "page": "loadbalancer"
    })


# ── JSON API ──────────────────────────────────────────────────────────────────

class CreateLBReq(BaseModel):
    name: str
    algorithm: str = "round_robin"
    scheme: str = "internet-facing"
    vpc_id: str
    target_instance_ids: List[str] = []


@router.post("/api/lbs")
async def api_create_lb(req: CreateLBReq, background_tasks: BackgroundTasks,
                         db: Session = Depends(get_db)):
    lb = create_lb(db, req.name, req.algorithm, req.vpc_id,
                   req.target_instance_ids, req.scheme)
    background_tasks.add_task(provision_lb_bg, lb.id)
    return {"success": True, "lb_id": lb.id}


@router.get("/api/lbs/{lb_id}/status")
async def api_lb_status(lb_id: str, db: Session = Depends(get_db)):
    lb = db.query(LoadBalancer).filter(LoadBalancer.id == lb_id).first()
    if not lb:
        return JSONResponse({"error": "not found"}, status_code=404)
    return {"status": lb.status, "host_port": lb.host_port, "dns_name": lb.dns_name}


class UpdateTargetsReq(BaseModel):
    target_instance_ids: List[str]


@router.put("/api/lbs/{lb_id}/targets")
async def api_update_targets(lb_id: str, req: UpdateTargetsReq,
                              background_tasks: BackgroundTasks,
                              db: Session = Depends(get_db)):
    lb = db.query(LoadBalancer).filter(LoadBalancer.id == lb_id).first()
    if not lb:
        return JSONResponse({"error": "not found"}, status_code=404)
    lb.target_instance_ids = req.target_instance_ids
    db.commit()
    background_tasks.add_task(update_lb_targets, lb_id)
    return {"success": True}


@router.delete("/api/lbs/{lb_id}")
async def api_delete_lb(lb_id: str, db: Session = Depends(get_db)):
    ok = delete_lb(db, lb_id)
    return {"success": ok}
