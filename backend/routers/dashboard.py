from collections import deque
from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session
import psutil

from models.database import get_db, Instance, Bucket, BucketObject, VPC, ActivityLog
from services.compute import sync_states
from templates_config import templates

router = APIRouter()

# Rolling 60-sample CPU history (~3 min at 3s poll interval)
_cpu_history: deque = deque(maxlen=60)


def _sample_cpu() -> float:
    cpu = psutil.cpu_percent(interval=0.1)
    _cpu_history.append(cpu)
    return cpu


@router.get("/")
async def dashboard(request: Request, db: Session = Depends(get_db)):
    sync_states(db)

    instances = db.query(Instance).filter(Instance.status != "terminated").all()
    buckets = db.query(Bucket).all()
    total_objects = db.query(BucketObject).count()
    vpc_count = db.query(VPC).filter(VPC.status == "available").count()
    logs = db.query(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(15).all()

    cpu = _sample_cpu()
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    # Pad history to 20 points for initial chart render
    history = list(_cpu_history)
    if len(history) < 20:
        history = [history[0] if history else cpu] * (20 - len(history)) + history

    return templates.TemplateResponse(request, "dashboard.html", {
        "instances": instances,
        "running_count": sum(1 for i in instances if i.status == "running"),
        "stopped_count": sum(1 for i in instances if i.status == "stopped"),
        "bucket_count": len(buckets),
        "object_count": total_objects,
        "vpc_count": vpc_count,
        "logs": logs,
        "host": {
            "cpu_pct": cpu,
            "cpu_history": history[-20:],
            "mem_pct": mem.percent,
            "mem_used": round(mem.used / 1024**3, 1),
            "mem_total": round(mem.total / 1024**3, 1),
            "disk_pct": disk.percent,
            "disk_used": round(disk.used / 1024**3, 1),
            "disk_total": round(disk.total / 1024**3, 1),
        },
        "page": "dashboard",
    })


@router.get("/api/host-metrics")
async def api_host_metrics():
    cpu = _sample_cpu()
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    return {
        "cpu_pct": cpu,
        "cpu_history": list(_cpu_history)[-20:],
        "mem_pct": mem.percent,
        "mem_used": round(mem.used / 1024**3, 1),
        "mem_total": round(mem.total / 1024**3, 1),
        "disk_pct": disk.percent,
    }
