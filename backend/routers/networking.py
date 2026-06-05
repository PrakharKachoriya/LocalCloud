from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List

from models.database import get_db, VPC, Subnet, SecurityGroup, Instance
from services.networking import create_vpc, delete_vpc, create_security_group, list_vpcs, get_vpc_resources
from templates_config import templates

router = APIRouter()


class CreateVpcReq(BaseModel):
    name: str
    cidr_block: str = "10.0.0.0/16"


class CreateSgReq(BaseModel):
    name: str
    description: str = ""
    vpc_id: str
    inbound_rules: List[dict] = []
    outbound_rules: List[dict] = []


@router.get("/")
async def networking_page(request: Request, db: Session = Depends(get_db)):
    vpcs = list_vpcs(db)
    vpc_data = []
    for vpc in vpcs:
        subnets = db.query(Subnet).filter(Subnet.vpc_id == vpc.id).count()
        sgs = db.query(SecurityGroup).filter(SecurityGroup.vpc_id == vpc.id).count()
        instances = db.query(Instance).filter(Instance.vpc_id == vpc.id,
                                               Instance.status != "terminated").count()
        vpc_data.append({"vpc": vpc, "subnets": subnets, "sgs": sgs, "instances": instances})

    sgs = db.query(SecurityGroup).order_by(SecurityGroup.created_at.desc()).all()
    return templates.TemplateResponse(request, "networking.html", {
        "vpc_data": vpc_data,
        "security_groups": sgs,
        "page": "networking",
    })


@router.get("/vpcs/{vpc_id}")
async def vpc_detail(request: Request, vpc_id: str, db: Session = Depends(get_db)):
    try:
        res = get_vpc_resources(db, vpc_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return templates.TemplateResponse(request, "vpc_detail.html", {
        "vpc": res["vpc"],
        "subnets": res["subnets"],
        "security_groups": res["security_groups"],
        "instances": res["instances"],
        "page": "networking",
    })


@router.post("/api/vpcs")
async def api_create_vpc(req: CreateVpcReq, db: Session = Depends(get_db)):
    try:
        vpc = create_vpc(db, req.name, req.cidr_block)
        return {"success": True, "vpc_id": vpc.id, "name": vpc.name}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/vpcs/{vpc_id}")
async def api_delete_vpc(vpc_id: str, db: Session = Depends(get_db)):
    try:
        delete_vpc(db, vpc_id)
        return {"success": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/security-groups")
async def api_create_sg(req: CreateSgReq, db: Session = Depends(get_db)):
    try:
        sg = create_security_group(db, req.name, req.description, req.vpc_id,
                                    req.inbound_rules, req.outbound_rules)
        return {"success": True, "sg_id": sg.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/activity")
async def activity_page(request: Request, db: Session = Depends(get_db)):
    from models.database import ActivityLog
    logs = db.query(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(100).all()
    return templates.TemplateResponse(request, "activity.html", {
        "logs": logs,
        "page": "activity",
    })
