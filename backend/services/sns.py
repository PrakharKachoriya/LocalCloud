import requests as _http
from models.database import SNSTopic, SNSSubscription, ActivityLog, gen_id


def create_topic(db, name, display_name=""):
    if db.query(SNSTopic).filter(SNSTopic.name == name).first():
        raise ValueError(f"Topic '{name}' already exists")
    t = SNSTopic(id=gen_id("topic"), name=name, display_name=display_name or "")
    db.add(t)
    db.add(ActivityLog(service="SNS", action="CreateTopic", resource_id=t.id,
                       resource_name=name, status="success", message=f"display_name={display_name}"))
    db.commit()
    db.refresh(t)
    return t


def delete_topic(db, topic_id):
    t = db.query(SNSTopic).filter(SNSTopic.id == topic_id).first()
    if not t:
        return False
    db.query(SNSSubscription).filter(SNSSubscription.topic_id == topic_id).delete()
    db.add(ActivityLog(service="SNS", action="DeleteTopic", resource_id=topic_id,
                       resource_name=t.name, status="success", message=""))
    db.delete(t)
    db.commit()
    return True


def subscribe(db, topic_id, protocol, endpoint):
    t = db.query(SNSTopic).filter(SNSTopic.id == topic_id).first()
    if not t:
        raise ValueError("Topic not found")
    sub = SNSSubscription(id=gen_id("sub"), topic_id=topic_id, protocol=protocol,
                          endpoint=endpoint, status="confirmed")
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


def unsubscribe(db, sub_id):
    sub = db.query(SNSSubscription).filter(SNSSubscription.id == sub_id).first()
    if not sub:
        return False
    db.delete(sub)
    db.commit()
    return True


def publish(db, topic_id, message, subject=""):
    t = db.query(SNSTopic).filter(SNSTopic.id == topic_id).first()
    if not t:
        raise ValueError("Topic not found")
    subs = db.query(SNSSubscription).filter(SNSSubscription.topic_id == topic_id).all()
    delivered, failed, results = 0, 0, []
    for sub in subs:
        try:
            if sub.protocol == "sqs":
                from services.sqs import send_message as _sqs_send
                _sqs_send(db, sub.endpoint, message)
                delivered += 1
                results.append({"endpoint": sub.endpoint, "protocol": "sqs", "status": "delivered"})
            elif sub.protocol in ("http", "https"):
                r = _http.post(sub.endpoint,
                               json={"Message": message, "Subject": subject, "TopicId": topic_id},
                               timeout=5)
                delivered += 1
                results.append({"endpoint": sub.endpoint, "protocol": sub.protocol,
                                "status": f"http {r.status_code}"})
            else:
                delivered += 1
                results.append({"endpoint": sub.endpoint, "protocol": "email", "status": "simulated"})
        except Exception as e:
            failed += 1
            results.append({"endpoint": sub.endpoint, "protocol": sub.protocol,
                            "status": f"failed: {e}"})
    db.add(ActivityLog(service="SNS", action="Publish", resource_id=topic_id,
                       resource_name=t.name, status="success",
                       message=f"delivered={delivered} failed={failed}"))
    db.commit()
    return {"delivered": delivered, "failed": failed, "results": results}


def list_topics(db):
    return db.query(SNSTopic).order_by(SNSTopic.created_at.desc()).all()


def list_subscriptions(db, topic_id):
    return db.query(SNSSubscription).filter(SNSSubscription.topic_id == topic_id).all()
