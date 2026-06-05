from fastapi import APIRouter, Request, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, RDSInstance, VPC
from services.rds import (
    create_rds, provision_rds_bg, stop_rds, start_rds, delete_rds,
    ENGINES, INSTANCE_CLASSES,
)
from templates_config import templates

router = APIRouter()


class CreateRDSReq(BaseModel):
    name: str
    engine: str
    instance_class: str = "db.t1.micro"
    db_name: str = "localcloud"
    master_username: str
    master_password: str
    vpc_id: Optional[str] = None


@router.get("/")
async def rds_page(request: Request, db: Session = Depends(get_db)):
    rds_instances = db.query(RDSInstance).order_by(RDSInstance.created_at.desc()).all()
    vpcs = db.query(VPC).filter(VPC.status == "available").all()
    return templates.TemplateResponse(request, "rds.html", {
        "rds_instances": rds_instances,
        "engines": ENGINES,
        "instance_classes": INSTANCE_CLASSES,
        "vpcs": vpcs,
        "page": "rds",
    })


# --- API routes must be declared before the /{rds_id} wildcard ---

@router.post("/api/instances")
async def api_create_rds(req: CreateRDSReq, background_tasks: BackgroundTasks,
                          db: Session = Depends(get_db)):
    try:
        rds = create_rds(db, req.name, req.engine, req.instance_class,
                         req.db_name, req.master_username, req.master_password, req.vpc_id)
        background_tasks.add_task(provision_rds_bg, rds.id)
        return {"success": True, "rds_id": rds.id, "status": rds.status}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/instances/{rds_id}/status")
async def api_rds_status(rds_id: str, db: Session = Depends(get_db)):
    rds = db.query(RDSInstance).filter(RDSInstance.id == rds_id).first()
    if not rds:
        raise HTTPException(status_code=404, detail="Not found")
    return {"status": rds.status, "endpoint": rds.endpoint}


@router.post("/api/instances/{rds_id}/stop")
async def api_rds_stop(rds_id: str, db: Session = Depends(get_db)):
    try:
        rds = stop_rds(db, rds_id)
        return {"success": True, "status": rds.status}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/instances/{rds_id}/start")
async def api_rds_start(rds_id: str, db: Session = Depends(get_db)):
    try:
        rds = start_rds(db, rds_id)
        return {"success": True, "status": rds.status}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/instances/{rds_id}")
async def api_rds_delete(rds_id: str, db: Session = Depends(get_db)):
    try:
        delete_rds(db, rds_id)
        return {"success": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- Detail page (wildcard — must come last) ---

@router.get("/{rds_id}")
async def rds_detail(request: Request, rds_id: str, db: Session = Depends(get_db)):
    rds = db.query(RDSInstance).filter(RDSInstance.id == rds_id).first()
    if not rds:
        raise HTTPException(status_code=404, detail="RDS instance not found")
    return templates.TemplateResponse(request, "rds_detail.html", {
        "rds": rds,
        "engines": ENGINES,
        "instance_classes": INSTANCE_CLASSES,
        "page": "rds",
    })
