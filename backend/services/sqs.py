from datetime import datetime, timedelta
import uuid
from models.database import SQSQueue, SQSMessage, ActivityLog, gen_id, SessionLocal


def create_queue(db, name, visibility_timeout=30, message_retention=86400):
    q = SQSQueue(
        id=gen_id("sqs"),
        name=name,
        visibility_timeout=visibility_timeout,
        message_retention=message_retention,
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    db.add(ActivityLog(
        service="SQS", action="CreateQueue", resource_id=q.id,
        resource_name=name, status="success",
        message=f"VisibilityTimeout={visibility_timeout}s"
    ))
    db.commit()
    return q


def delete_queue(db, queue_id):
    q = db.query(SQSQueue).filter(SQSQueue.id == queue_id).first()
    if not q:
        return False
    db.query(SQSMessage).filter(SQSMessage.queue_id == queue_id).delete()
    db.delete(q)
    db.commit()
    return True


def send_message(db, queue_id, body):
    msg = SQSMessage(
        queue_id=queue_id,
        message_id=gen_id("msg"),
        body=body,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


def receive_messages(db, queue_id, max_messages=1):
    """Return up to max_messages visible messages and mark them invisible."""
    now = datetime.utcnow()
    q = db.query(SQSQueue).filter(SQSQueue.id == queue_id).first()
    if not q:
        return []
    msgs = (
        db.query(SQSMessage)
        .filter(
            SQSMessage.queue_id == queue_id,
            SQSMessage.is_deleted == False,
            (SQSMessage.visible_after == None) | (SQSMessage.visible_after <= now),
        )
        .limit(max_messages)
        .all()
    )
    result = []
    for msg in msgs:
        msg.receipt_handle = str(uuid.uuid4())
        msg.visible_after = now + timedelta(seconds=q.visibility_timeout)
        msg.receive_count += 1
        result.append({
            "message_id": msg.message_id,
            "body": msg.body,
            "receipt_handle": msg.receipt_handle,
            "receive_count": msg.receive_count,
        })
    db.commit()
    return result


def delete_message(db, queue_id, receipt_handle):
    """Delete a message by receipt handle (acknowledges processing)."""
    msg = db.query(SQSMessage).filter(
        SQSMessage.queue_id == queue_id,
        SQSMessage.receipt_handle == receipt_handle,
        SQSMessage.is_deleted == False,
    ).first()
    if not msg:
        return False
    msg.is_deleted = True
    db.commit()
    return True


def purge_queue(db, queue_id):
    db.query(SQSMessage).filter(SQSMessage.queue_id == queue_id).update({"is_deleted": True})
    db.commit()


def get_queue_stats(db, queue_id):
    now = datetime.utcnow()
    total = db.query(SQSMessage).filter(
        SQSMessage.queue_id == queue_id, SQSMessage.is_deleted == False
    ).count()
    visible = db.query(SQSMessage).filter(
        SQSMessage.queue_id == queue_id,
        SQSMessage.is_deleted == False,
        (SQSMessage.visible_after == None) | (SQSMessage.visible_after <= now),
    ).count()
    in_flight = total - visible
    return {"total": total, "visible": visible, "in_flight": in_flight}


def list_queues(db):
    return db.query(SQSQueue).order_by(SQSQueue.created_at).all()


def get_messages(db, queue_id, limit=50):
    """List all non-deleted messages for a queue (for the detail view)."""
    now = datetime.utcnow()
    msgs = (
        db.query(SQSMessage)
        .filter(SQSMessage.queue_id == queue_id, SQSMessage.is_deleted == False)
        .order_by(SQSMessage.sent_at.desc())
        .limit(limit)
        .all()
    )
    result = []
    for m in msgs:
        in_flight = (m.visible_after is not None and m.visible_after > now)
        result.append({
            "id": m.id,
            "message_id": m.message_id,
            "body": m.body,
            "receipt_handle": m.receipt_handle,
            "receive_count": m.receive_count,
            "sent_at": m.sent_at.strftime("%Y-%m-%d %H:%M:%S") if m.sent_at else "",
            "status": "in-flight" if in_flight else "visible",
            "visible_after": m.visible_after.strftime("%H:%M:%S") if m.visible_after else None,
        })
    return result
