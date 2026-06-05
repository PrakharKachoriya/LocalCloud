import asyncio
from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, APIGateway, APIRoute
from services.apigw import (
    create_api, delete_api, create_route, delete_route, list_routes, invoke_route
)
from templates_config import templates

router = APIRouter()


class CreateAPIReq(BaseModel):
    name: str
    description: Optional[str] = ""
    stage: Optional[str] = "prod"


class CreateRouteReq(BaseModel):
    method: str
    path: str
    integration_type: str
    integration_target: str


@router.get("/")
async def apigw_page(request: Request, db: Session = Depends(get_db)):
    apis = db.query(APIGateway).order_by(APIGateway.created_at.desc()).all()
    api_data = [{"api": a, "route_count": len(list_routes(db, a.id))} for a in apis]
    return templates.TemplateResponse(request, "apigw.html", {"api_data": api_data, "page": "apigw"})


@router.get("/{api_id}")
async def apigw_detail(request: Request, api_id: str, db: Session = Depends(get_db)):
    api = db.query(APIGateway).filter(APIGateway.id == api_id).first()
    if not api:
        raise HTTPException(status_code=404, detail="API not found")
    routes = list_routes(db, api_id)
    return templates.TemplateResponse(request, "apigw_detail.html", {
        "api": api, "routes": routes, "page": "apigw"
    })


@router.post("/api/gateways")
async def api_create(req: CreateAPIReq, db: Session = Depends(get_db)):
    try:
        a = create_api(db, req.name, req.description, req.stage)
        return {"success": True, "api_id": a.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/gateways/{api_id}")
async def api_delete(api_id: str, db: Session = Depends(get_db)):
    if not delete_api(db, api_id):
        raise HTTPException(status_code=404, detail="API not found")
    return {"success": True}


@router.post("/api/gateways/{api_id}/routes")
async def api_create_route(api_id: str, req: CreateRouteReq, db: Session = Depends(get_db)):
    try:
        r = create_route(db, api_id, req.method, req.path, req.integration_type, req.integration_target)
        return {"success": True, "route_id": r.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/routes/{route_id}")
async def api_delete_route(route_id: str, db: Session = Depends(get_db)):
    if not delete_route(db, route_id):
        raise HTTPException(status_code=404, detail="Route not found")
    return {"success": True}


@router.api_route("/invoke/{api_id}/{stage}/{path:path}",
                  methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def api_invoke(api_id: str, stage: str, path: str, request: Request,
                     db: Session = Depends(get_db)):
    body = None
    try:
        body = await request.json()
    except Exception:
        pass

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None, lambda: invoke_route(db, api_id, stage, request.method, path, body,
                                   dict(request.headers))
    )
    return JSONResponse(
        content={"status_code": result["status_code"], "body": result["body"],
                 "exit_code": result.get("exit_code")},
        status_code=result["status_code"],
    )


@router.get("/api/gateways")
async def api_list_gateways(db: Session = Depends(get_db)):
    from services.apigw import list_apis
    apis = list_apis(db)
    return [{"id": a.id, "name": a.name, "stage": a.stage,
             "route_count": len(list_routes(db, a.id)),
             "created_at": str(a.created_at)} for a in apis]
