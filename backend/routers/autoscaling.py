from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List

from models.database import get_db, AutoScalingGroup, ScalingActivity, Instance, VPC
from services.autoscaling import create_asg, delete_asg, _evaluate_asg
from services.compute import IMAGES, INSTANCE_TYPES
from templates_config import templates

router = APIRouter()


class CreateASGReq(BaseModel):
    name: str
    min_size: int = 1
    max_size: int = 3
    desired_capacity: int = 1
    instance_type: str = "t1.micro"
    image: str = "ubuntu:22.04"
    vpc_id: Optional[str] = None
    security_group_ids: Optional[List[str]] = []
    scale_out_cpu: int = 70
    scale_in_cpu: int = 30
    cooldown_seconds: int = 120


class SetDesiredReq(BaseModel):
    desired: int


@router.get("/")
async def autoscaling_page(request: Request, db: Session = Depends(get_db)):
    asgs = db.query(AutoScalingGroup).order_by(AutoScalingGroup.created_at.desc()).all()
    instances = db.query(Instance).filter(Instance.status == "running").all()
    vpcs = db.query(VPC).filter(VPC.status == "available").all()
    return templates.TemplateResponse(request, "autoscaling.html", {
        "asgs": asgs,
        "instances": instances,
        "vpcs": vpcs,
        "images": IMAGES,
        "instance_types": INSTANCE_TYPES,
        "page": "autoscaling",
    })


# --- API routes must be declared before the /{asg_id} wildcard ---

@router.post("/api/asgs")
async def api_create_asg(req: CreateASGReq, db: Session = Depends(get_db)):
    try:
        asg = create_asg(
            db, req.name, req.min_size, req.max_size, req.desired_capacity,
            req.instance_type, req.image, req.vpc_id, req.security_group_ids,
            req.scale_out_cpu, req.scale_in_cpu, req.cooldown_seconds,
        )
        return {"success": True, "asg_id": asg.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/api/asgs/{asg_id}/desired")
async def api_set_desired(asg_id: str, req: SetDesiredReq, db: Session = Depends(get_db)):
    asg = db.query(AutoScalingGroup).filter(AutoScalingGroup.id == asg_id).first()
    if not asg:
        raise HTTPException(status_code=404, detail="ASG not found")
    # Clamp to min/max
    clamped = max(asg.min_size, min(asg.max_size, req.desired))
    asg.desired_capacity = clamped
    db.commit()
    # Trigger immediate evaluation
    try:
        _evaluate_asg(db, asg)
    except Exception:
        pass
    return {"success": True, "desired_capacity": clamped}


@router.delete("/api/asgs/{asg_id}")
async def api_delete_asg(asg_id: str, terminate: bool = False, db: Session = Depends(get_db)):
    ok = delete_asg(db, asg_id, terminate_instances=terminate)
    if not ok:
        raise HTTPException(status_code=404, detail="ASG not found")
    return {"success": True}


# --- Detail page (wildcard — must come last) ---

@router.get("/{asg_id}")
async def asg_detail(request: Request, asg_id: str, db: Session = Depends(get_db)):
    asg = db.query(AutoScalingGroup).filter(AutoScalingGroup.id == asg_id).first()
    if not asg:
        raise HTTPException(status_code=404, detail="Auto Scaling Group not found")
    managed_instances = db.query(Instance).filter(
        Instance.id.in_(asg.instance_ids or [])
    ).all()
    activities = db.query(ScalingActivity).filter(
        ScalingActivity.asg_id == asg_id
    ).order_by(ScalingActivity.created_at.desc()).limit(20).all()
    return templates.TemplateResponse(request, "asg_detail.html", {
        "asg": asg,
        "managed_instances": managed_instances,
        "activities": activities,
        "page": "autoscaling",
    })
