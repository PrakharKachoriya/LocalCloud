from fastapi import APIRouter, Request, Depends
from sqlalchemy.orm import Session

from models.database import get_db, Instance
from services.cloudwatch import get_metrics, get_latest_metrics
from templates_config import templates

router = APIRouter()


@router.get("/")
async def cloudwatch_page(request: Request, db: Session = Depends(get_db)):
    instances = db.query(Instance).filter(Instance.status == "running").all()
    return templates.TemplateResponse(request, "cloudwatch.html", {
        "instances": instances,
        "page": "cloudwatch",
    })


@router.get("/api/metrics/{resource_id}/{metric_name}")
async def api_get_metrics(resource_id: str, metric_name: str, hours: int = 1):
    return get_metrics(resource_id, metric_name, hours)


@router.get("/api/summary/{resource_id}")
async def api_get_summary(resource_id: str):
    return get_latest_metrics(resource_id)
