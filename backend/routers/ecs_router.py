from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List, Dict

from models.database import get_db, ECSCluster, ECSTaskDefinition, ECSTask
from services.ecs import (
    create_cluster, delete_cluster, register_task_definition,
    deregister_task_definition, run_task, stop_task, list_tasks, list_task_definitions,
)
from templates_config import templates

router = APIRouter()


class CreateClusterReq(BaseModel):
    name: str


class RegisterTaskDefReq(BaseModel):
    family: str
    image: str
    cpu: Optional[str] = "256"
    memory: Optional[str] = "512"
    command: Optional[List[str]] = []
    env_vars: Optional[Dict[str, str]] = {}


class RunTaskReq(BaseModel):
    task_def_id: str


@router.get("/")
async def ecs_page(request: Request, db: Session = Depends(get_db)):
    clusters = db.query(ECSCluster).order_by(ECSCluster.created_at.desc()).all()
    task_defs = list_task_definitions(db)
    cluster_data = []
    for c in clusters:
        running = db.query(ECSTask).filter(
            ECSTask.cluster_id == c.id, ECSTask.status == "RUNNING"
        ).count()
        cluster_data.append({"cluster": c, "running_tasks": running})
    return templates.TemplateResponse(request, "ecs.html", {
        "cluster_data": cluster_data, "task_defs": task_defs, "page": "ecs"
    })


@router.get("/clusters/{cluster_id}")
async def ecs_cluster_detail(request: Request, cluster_id: str, db: Session = Depends(get_db)):
    cluster = db.query(ECSCluster).filter(ECSCluster.id == cluster_id).first()
    if not cluster:
        raise HTTPException(status_code=404, detail="Cluster not found")
    task_defs = list_task_definitions(db)
    tasks = list_tasks(db, cluster_id)
    return templates.TemplateResponse(request, "ecs_cluster.html", {
        "cluster": cluster, "tasks": tasks, "task_defs": task_defs, "page": "ecs"
    })


@router.post("/api/clusters")
async def api_create_cluster(req: CreateClusterReq, db: Session = Depends(get_db)):
    try:
        c = create_cluster(db, req.name)
        return {"success": True, "cluster_id": c.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/clusters/{cluster_id}")
async def api_delete_cluster(cluster_id: str, db: Session = Depends(get_db)):
    if not delete_cluster(db, cluster_id):
        raise HTTPException(status_code=404, detail="Cluster not found")
    return {"success": True}


@router.post("/api/task-definitions")
async def api_register_task_def(req: RegisterTaskDefReq, db: Session = Depends(get_db)):
    try:
        td = register_task_definition(db, req.family, req.image, req.cpu, req.memory,
                                      req.command, req.env_vars)
        return {"success": True, "task_def_id": td.id, "revision": td.revision}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/task-definitions/{task_def_id}")
async def api_deregister_task_def(task_def_id: str, db: Session = Depends(get_db)):
    if not deregister_task_definition(db, task_def_id):
        raise HTTPException(status_code=404, detail="Task definition not found")
    return {"success": True}


@router.post("/api/clusters/{cluster_id}/run-task")
async def api_run_task(cluster_id: str, req: RunTaskReq, db: Session = Depends(get_db)):
    try:
        task = run_task(db, cluster_id, req.task_def_id)
        return {"success": True, "task_id": task.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/tasks/{task_id}/stop")
async def api_stop_task(task_id: str, db: Session = Depends(get_db)):
    if not stop_task(db, task_id):
        raise HTTPException(status_code=404, detail="Task not found")
    return {"success": True}


@router.get("/api/clusters/{cluster_id}/tasks")
async def api_list_tasks(cluster_id: str, db: Session = Depends(get_db)):
    tasks = list_tasks(db, cluster_id)
    return [
        {
            "task_id": t["task"].id,
            "status": t["task"].status,
            "family": f"{t['task_def'].family}:{t['task_def'].revision}" if t["task_def"] else "unknown",
            "started_at": t["task"].started_at.strftime("%H:%M:%S") if t["task"].started_at else "",
            "stopped_at": t["task"].stopped_at.strftime("%H:%M:%S") if t["task"].stopped_at else "",
            "stop_code": t["task"].stop_code or "",
        }
        for t in tasks
    ]


@router.get("/api/clusters")
async def api_list_clusters(db: Session = Depends(get_db)):
    from services.ecs import list_clusters
    clusters = list_clusters(db)
    return [{"id": c.id, "name": c.name, "status": c.status,
             "created_at": str(c.created_at)} for c in clusters]

@router.get("/api/task-definitions")
async def api_list_task_defs(db: Session = Depends(get_db)):
    tds = list_task_definitions(db)
    return [{"id": td.id, "family": td.family, "revision": td.revision,
             "image": td.image, "status": td.status} for td in tds]
