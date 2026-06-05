from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, SQSQueue, SQSMessage
from services.sqs import (
    create_queue, delete_queue, send_message, receive_messages,
    delete_message, purge_queue, get_queue_stats, list_queues, get_messages,
)
from templates_config import templates

router = APIRouter()


class CreateQueueReq(BaseModel):
    name: str
    visibility_timeout: Optional[int] = 30
    message_retention: Optional[int] = 86400


class SendMessageReq(BaseModel):
    body: str


class ReceiveReq(BaseModel):
    max_messages: Optional[int] = 1


class DeleteMessageReq(BaseModel):
    queue_id: str
    receipt_handle: str


@router.get("/")
async def sqs_page(request: Request, db: Session = Depends(get_db)):
    queues = list_queues(db)
    queue_data = []
    for q in queues:
        stats = get_queue_stats(db, q.id)
        queue_data.append({"queue": q, "stats": stats})
    return templates.TemplateResponse(request, "sqs.html", {
        "queue_data": queue_data,
        "page": "sqs",
    })


@router.get("/{queue_id}")
async def sqs_detail(request: Request, queue_id: str, db: Session = Depends(get_db)):
    q = db.query(SQSQueue).filter(SQSQueue.id == queue_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Queue not found")
    stats = get_queue_stats(db, queue_id)
    messages = get_messages(db, queue_id, limit=50)
    return templates.TemplateResponse(request, "sqs_detail.html", {
        "queue": q,
        "stats": stats,
        "messages": messages,
        "page": "sqs",
    })


@router.post("/api/queues")
async def api_create_queue(req: CreateQueueReq, db: Session = Depends(get_db)):
    try:
        q = create_queue(db, req.name, req.visibility_timeout, req.message_retention)
        return {"success": True, "queue_id": q.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/queues/{queue_id}")
async def api_delete_queue(queue_id: str, db: Session = Depends(get_db)):
    ok = delete_queue(db, queue_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Queue not found")
    return {"success": True}


@router.post("/api/queues/{queue_id}/messages")
async def api_send_message(queue_id: str, req: SendMessageReq, db: Session = Depends(get_db)):
    q = db.query(SQSQueue).filter(SQSQueue.id == queue_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Queue not found")
    msg = send_message(db, queue_id, req.body)
    return {"success": True, "message_id": msg.message_id}


@router.post("/api/queues/{queue_id}/receive")
async def api_receive_messages(queue_id: str, req: ReceiveReq, db: Session = Depends(get_db)):
    q = db.query(SQSQueue).filter(SQSQueue.id == queue_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Queue not found")
    msgs = receive_messages(db, queue_id, req.max_messages)
    return {"messages": msgs}


@router.delete("/api/queues/{queue_id}/messages")
async def api_purge_queue(queue_id: str, db: Session = Depends(get_db)):
    q = db.query(SQSQueue).filter(SQSQueue.id == queue_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Queue not found")
    purge_queue(db, queue_id)
    return {"success": True}


@router.post("/api/messages/delete")
async def api_delete_message(req: DeleteMessageReq, db: Session = Depends(get_db)):
    ok = delete_message(db, req.queue_id, req.receipt_handle)
    if not ok:
        raise HTTPException(status_code=404, detail="Message not found or already deleted")
    return {"success": True}


@router.get("/api/queues")
async def api_list_queues(db: Session = Depends(get_db)):
    queues = list_queues(db)
    return [{"id": q.id, "name": q.name, "visibility_timeout": q.visibility_timeout,
             "message_retention": q.message_retention, "created_at": str(q.created_at)} for q in queues]
