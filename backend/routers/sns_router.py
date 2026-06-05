from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, SNSTopic, SNSSubscription
from services.sns import (
    create_topic, delete_topic, subscribe, unsubscribe, publish,
    list_topics, list_subscriptions,
)
from templates_config import templates

router = APIRouter()


class CreateTopicReq(BaseModel):
    name: str
    display_name: Optional[str] = ""


class SubscribeReq(BaseModel):
    protocol: str
    endpoint: str


class PublishReq(BaseModel):
    message: str
    subject: Optional[str] = ""


@router.get("/")
async def sns_page(request: Request, db: Session = Depends(get_db)):
    topics = list_topics(db)
    topic_data = [{"topic": t, "sub_count": len(list_subscriptions(db, t.id))} for t in topics]
    return templates.TemplateResponse(request, "sns.html", {"topic_data": topic_data, "page": "sns"})


@router.get("/{topic_id}")
async def sns_detail(request: Request, topic_id: str, db: Session = Depends(get_db)):
    topic = db.query(SNSTopic).filter(SNSTopic.id == topic_id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    subs = list_subscriptions(db, topic_id)
    return templates.TemplateResponse(request, "sns_detail.html", {
        "topic": topic, "subscriptions": subs, "page": "sns"
    })


@router.post("/api/topics")
async def api_create_topic(req: CreateTopicReq, db: Session = Depends(get_db)):
    try:
        t = create_topic(db, req.name, req.display_name)
        return {"success": True, "topic_id": t.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/topics/{topic_id}")
async def api_delete_topic(topic_id: str, db: Session = Depends(get_db)):
    if not delete_topic(db, topic_id):
        raise HTTPException(status_code=404, detail="Topic not found")
    return {"success": True}


@router.post("/api/topics/{topic_id}/subscribe")
async def api_subscribe(topic_id: str, req: SubscribeReq, db: Session = Depends(get_db)):
    try:
        sub = subscribe(db, topic_id, req.protocol, req.endpoint)
        return {"success": True, "subscription_id": sub.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/subscriptions/{sub_id}")
async def api_unsubscribe(sub_id: str, db: Session = Depends(get_db)):
    if not unsubscribe(db, sub_id):
        raise HTTPException(status_code=404, detail="Subscription not found")
    return {"success": True}


@router.post("/api/topics/{topic_id}/publish")
async def api_publish(topic_id: str, req: PublishReq, db: Session = Depends(get_db)):
    try:
        result = publish(db, topic_id, req.message, req.subject)
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/topics")
async def api_list_topics(db: Session = Depends(get_db)):
    topics = list_topics(db)
    return [{"id": t.id, "name": t.name, "display_name": t.display_name,
             "created_at": str(t.created_at)} for t in topics]
