from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, SSMParameter
from services.parameter_store import (
    put_parameter, get_parameter, delete_parameter,
    get_parameters_by_path, list_parameters
)
from templates_config import templates

router = APIRouter()


class PutParamReq(BaseModel):
    name: str
    value: str
    param_type: Optional[str] = "String"
    description: Optional[str] = ""


@router.get("/")
async def param_page(request: Request, db: Session = Depends(get_db)):
    params = list_parameters(db)
    return templates.TemplateResponse(request, "parameter_store.html", {
        "params": params, "page": "paramstore"
    })


@router.post("/api/parameters")
async def api_put(req: PutParamReq, db: Session = Depends(get_db)):
    try:
        p = put_parameter(db, req.name, req.value, req.param_type, req.description)
        return {"success": True, "parameter_id": p.id, "version": p.version}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/parameters")
async def api_list(db: Session = Depends(get_db)):
    params = list_parameters(db)
    return [{"name": p.name, "type": p.param_type, "version": p.version,
             "description": p.description} for p in params]


@router.get("/api/by-path")
async def api_by_path(path: str, db: Session = Depends(get_db)):
    return get_parameters_by_path(db, path)


@router.get("/api/value/{name:path}")
async def api_get(name: str, db: Session = Depends(get_db)):
    result = get_parameter(db, "/" + name if not name.startswith("/") else name)
    if not result:
        raise HTTPException(status_code=404, detail="Parameter not found")
    return result


@router.delete("/api/parameters/{name:path}")
async def api_delete(name: str, db: Session = Depends(get_db)):
    param_name = "/" + name if not name.startswith("/") else name
    if not delete_parameter(db, param_name):
        raise HTTPException(status_code=404, detail="Parameter not found")
    return {"success": True}
