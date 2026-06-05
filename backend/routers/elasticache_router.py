from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, CacheCluster
from services.elasticache import create_cluster, delete_cluster, list_clusters, get_cluster, ENGINES, NODE_TYPES
from templates_config import templates

router = APIRouter()


class CreateClusterReq(BaseModel):
    name: str
    engine: str
    node_type: Optional[str] = "cache.t1.micro"
    num_nodes: Optional[int] = 1


@router.get("/")
async def elasticache_page(request: Request, db: Session = Depends(get_db)):
    clusters = list_clusters(db)
    return templates.TemplateResponse(request, "elasticache.html", {
        "clusters": clusters, "engines": ENGINES, "node_types": NODE_TYPES, "page": "elasticache"
    })


@router.get("/{cluster_id}")
async def elasticache_detail(request: Request, cluster_id: str, db: Session = Depends(get_db)):
    c = get_cluster(db, cluster_id)
    if not c:
        raise HTTPException(status_code=404, detail="Cluster not found")
    engine_info = ENGINES.get(c.engine, {})
    return templates.TemplateResponse(request, "elasticache_detail.html", {
        "cluster": c, "engine_info": engine_info, "page": "elasticache"
    })


@router.post("/api/clusters")
async def api_create(req: CreateClusterReq, db: Session = Depends(get_db)):
    try:
        c = create_cluster(db, req.name, req.engine, req.node_type, req.num_nodes)
        return {"success": True, "cluster_id": c.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/clusters/{cluster_id}")
async def api_delete(cluster_id: str, db: Session = Depends(get_db)):
    if not delete_cluster(db, cluster_id):
        raise HTTPException(status_code=404, detail="Cluster not found")
    return {"success": True}


@router.get("/api/clusters")
async def api_list_clusters(db: Session = Depends(get_db)):
    clusters = list_clusters(db)
    return [{"id": c.id, "name": c.name, "engine": c.engine, "status": c.status,
             "endpoint": c.endpoint, "node_type": c.node_type,
             "created_at": str(c.created_at)} for c in clusters]
