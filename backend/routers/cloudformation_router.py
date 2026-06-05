from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, Dict

from models.database import get_db, CFStack, CFStackResource
from services.cloudformation import create_stack, delete_stack, list_stacks, describe_stack
from templates_config import templates

router = APIRouter()


class CreateStackReq(BaseModel):
    name: str
    template_body: str
    parameters: Optional[Dict[str, str]] = {}


@router.get("/")
async def cf_page(request: Request, db: Session = Depends(get_db)):
    stacks = list_stacks(db)
    stack_data = []
    for s in stacks:
        res_count = db.query(CFStackResource).filter(CFStackResource.stack_id == s.id).count()
        stack_data.append({"stack": s, "resource_count": res_count})
    return templates.TemplateResponse(request, "cloudformation.html", {
        "stack_data": stack_data, "page": "cloudformation"
    })


@router.get("/{stack_id}")
async def cf_detail(request: Request, stack_id: str, db: Session = Depends(get_db)):
    result = describe_stack(db, stack_id)
    if not result:
        raise HTTPException(status_code=404, detail="Stack not found")
    return templates.TemplateResponse(request, "cloudformation_detail.html", {
        "stack": result["stack"], "resources": result["resources"], "page": "cloudformation"
    })


@router.post("/api/stacks")
async def api_create(req: CreateStackReq, db: Session = Depends(get_db)):
    try:
        s = create_stack(db, req.name, req.template_body, req.parameters)
        return {"success": True, "stack_id": s.id, "status": s.status}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/stacks/{stack_id}")
async def api_delete(stack_id: str, db: Session = Depends(get_db)):
    if not delete_stack(db, stack_id):
        raise HTTPException(status_code=404, detail="Stack not found")
    return {"success": True}


@router.get("/api/stacks")
async def api_list_stacks(db: Session = Depends(get_db)):
    stacks = list_stacks(db)
    return [{"id": s.id, "name": s.name, "status": s.status,
             "created_at": str(s.created_at)} for s in stacks]
