from fastapi import APIRouter, Request, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List

from models.database import get_db, Instance, VPC, SecurityGroup
from services.compute import (
    launch_instance, launch_docker_bg,
    stop_instance, start_instance, terminate_instance,
    get_instance_logs, get_instance_stats, sync_states, INSTANCE_TYPES, IMAGES,
)
from templates_config import templates

router = APIRouter()


class LaunchReq(BaseModel):
    name: str
    instance_type: str
    image: str
    vpc_id: Optional[str] = None
    security_group_ids: Optional[List[str]] = []
    key_pair: Optional[str] = None


@router.get("/")
async def compute_page(request: Request, db: Session = Depends(get_db)):
    sync_states(db)
    instances = db.query(Instance).filter(Instance.status != "terminated").order_by(Instance.created_at.desc()).all()
    return templates.TemplateResponse(request, "compute.html", {
        "instances": instances,
        "instance_types": INSTANCE_TYPES,
        "page": "compute",
    })


@router.get("/launch")
async def launch_page(request: Request, db: Session = Depends(get_db)):
    vpcs = db.query(VPC).filter(VPC.status == "available").all()
    sgs = db.query(SecurityGroup).all()
    return templates.TemplateResponse(request, "compute_launch.html", {
        "instance_types": INSTANCE_TYPES,
        "images": IMAGES,
        "vpcs": vpcs,
        "security_groups": sgs,
        "page": "compute",
    })


@router.get("/instances/{instance_id}")
async def instance_detail(request: Request, instance_id: str, db: Session = Depends(get_db)):
    instance = db.query(Instance).filter(Instance.id == instance_id).first()
    if not instance:
        raise HTTPException(status_code=404, detail="Instance not found")
    return templates.TemplateResponse(request, "instance_detail.html", {
        "instance": instance,
        "specs": INSTANCE_TYPES.get(instance.instance_type, {}),
        "image_info": IMAGES.get(instance.image, {}),
        "stats": get_instance_stats(instance),
        "logs": get_instance_logs(instance, 60) if instance.container_id else "",
        "page": "compute",
    })


@router.post("/api/instances")
async def api_launch(req: LaunchReq, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    try:
        inst = launch_instance(db, req.name, req.instance_type, req.image,
                               req.vpc_id, req.security_group_ids, req.key_pair)
        # Docker pull + container start runs in background — endpoint returns immediately
        background_tasks.add_task(launch_docker_bg, inst.id)
        return {"success": True, "instance_id": inst.id, "status": inst.status}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/instances/{iid}/status")
async def api_status(iid: str, db: Session = Depends(get_db)):
    inst = db.query(Instance).filter(Instance.id == iid).first()
    if not inst:
        raise HTTPException(status_code=404)
    return {"status": inst.status, "private_ip": inst.private_ip}


@router.post("/api/instances/{iid}/stop")
async def api_stop(iid: str, db: Session = Depends(get_db)):
    try:
        return {"success": True, "status": stop_instance(db, iid).status}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/instances/{iid}/start")
async def api_start(iid: str, db: Session = Depends(get_db)):
    try:
        return {"success": True, "status": start_instance(db, iid).status}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/instances/{iid}")
async def api_terminate(iid: str, db: Session = Depends(get_db)):
    try:
        return {"success": True, "status": terminate_instance(db, iid).status}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/instances/{iid}/stats")
async def api_stats(iid: str, db: Session = Depends(get_db)):
    inst = db.query(Instance).filter(Instance.id == iid).first()
    if not inst:
        raise HTTPException(status_code=404)
    return get_instance_stats(inst) or {}


@router.get("/api/instances/{iid}/logs")
async def api_logs(iid: str, lines: int = 100, db: Session = Depends(get_db)):
    inst = db.query(Instance).filter(Instance.id == iid).first()
    if not inst:
        raise HTTPException(status_code=404)
    return {"logs": get_instance_logs(inst, lines)}
