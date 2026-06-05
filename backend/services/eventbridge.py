import json
import re
from datetime import datetime
from models.database import EventBus, EventRule, EventTarget, ActivityLog, gen_id, SessionLocal


def create_bus(db, name):
    if db.query(EventBus).filter(EventBus.name == name).first():
        raise ValueError(f"Bus '{name}' already exists")
    bus = EventBus(id=gen_id("bus"), name=name)
    db.add(bus)
    db.add(ActivityLog(service="EventBridge", action="CreateBus", resource_id=bus.id,
                       resource_name=name, status="success", message=""))
    db.commit()
    db.refresh(bus)
    return bus


def delete_bus(db, bus_id):
    bus = db.query(EventBus).filter(EventBus.id == bus_id).first()
    if not bus:
        return False
    rules = db.query(EventRule).filter(EventRule.bus_id == bus_id).all()
    for rule in rules:
        db.query(EventTarget).filter(EventTarget.rule_id == rule.id).delete()
        db.delete(rule)
    db.add(ActivityLog(service="EventBridge", action="DeleteBus", resource_id=bus_id,
                       resource_name=bus.name, status="success", message=""))
    db.delete(bus)
    db.commit()
    return True


def create_rule(db, bus_id, name, rule_type, schedule_expression=None,
                event_pattern=None, description="", state="ENABLED"):
    rule = EventRule(
        id=gen_id("rule"),
        bus_id=bus_id,
        name=name,
        state=state,
        rule_type=rule_type,
        schedule_expression=schedule_expression,
        event_pattern=event_pattern,
        description=description or "",
    )
    db.add(rule)
    db.add(ActivityLog(service="EventBridge", action="CreateRule", resource_id=rule.id,
                       resource_name=name, status="success",
                       message=f"type={rule_type} state={state}"))
    db.commit()
    db.refresh(rule)
    return rule


def delete_rule(db, rule_id):
    rule = db.query(EventRule).filter(EventRule.id == rule_id).first()
    if not rule:
        return False
    db.query(EventTarget).filter(EventTarget.rule_id == rule_id).delete()
    db.delete(rule)
    db.commit()
    return True


def toggle_rule(db, rule_id):
    rule = db.query(EventRule).filter(EventRule.id == rule_id).first()
    if not rule:
        return False
    rule.state = "DISABLED" if rule.state == "ENABLED" else "ENABLED"
    db.commit()
    return rule.state


def add_target(db, rule_id, target_type, target_id, input_json=None):
    target = EventTarget(id=gen_id("tgt"), rule_id=rule_id, target_type=target_type,
                         target_id=target_id, input_json=input_json)
    db.add(target)
    db.commit()
    db.refresh(target)
    return target


def remove_target(db, target_id):
    t = db.query(EventTarget).filter(EventTarget.id == target_id).first()
    if not t:
        return False
    db.delete(t)
    db.commit()
    return True


def _parse_rate_seconds(expr):
    m = re.match(r"rate\((\d+)\s+(minute|minutes|hour|hours|day|days)\)", expr.strip(), re.I)
    if not m:
        return None
    val, unit = int(m.group(1)), m.group(2).lower()
    if "minute" in unit:
        return val * 60
    if "hour" in unit:
        return val * 3600
    if "day" in unit:
        return val * 86400
    return None


def _fire_target(db, target, event_data):
    try:
        payload = target.input_json if target.input_json else json.dumps(event_data)
        if target.target_type == "lambda":
            from models.database import LambdaInvocation
            from services.lambda_svc import invoke_function
            inv = LambdaInvocation(function_id=target.target_id, status="running")
            db.add(inv)
            db.commit()
            db.refresh(inv)
            invoke_function(target.target_id, inv.id)
        elif target.target_type == "sqs":
            from services.sqs import send_message
            send_message(db, target.target_id, payload)
        elif target.target_type == "sns":
            from services.sns import publish
            publish(db, target.target_id, payload)
    except Exception:
        pass


def put_event(db, bus_id, source, detail_type, detail_json):
    rules = db.query(EventRule).filter(
        EventRule.bus_id == bus_id,
        EventRule.state == "ENABLED",
        EventRule.rule_type == "pattern",
    ).all()
    fired = 0
    event_data = {"source": source, "detail-type": detail_type,
                  "detail": detail_json, "bus_id": bus_id}
    for rule in rules:
        try:
            pattern = json.loads(rule.event_pattern) if rule.event_pattern else {}
            match = True
            if "source" in pattern and source not in (pattern["source"] if isinstance(pattern["source"], list) else [pattern["source"]]):
                match = False
            if "detail-type" in pattern and detail_type not in (pattern["detail-type"] if isinstance(pattern["detail-type"], list) else [pattern["detail-type"]]):
                match = False
            if match:
                targets = db.query(EventTarget).filter(EventTarget.rule_id == rule.id).all()
                for t in targets:
                    _fire_target(db, t, event_data)
                rule.last_fired_at = datetime.utcnow()
                fired += 1
        except Exception:
            pass
    db.commit()
    return {"fired_rules": fired}


def check_scheduled_rules(db):
    now = datetime.utcnow()
    rules = db.query(EventRule).filter(
        EventRule.state == "ENABLED",
        EventRule.rule_type == "schedule",
    ).all()
    for rule in rules:
        if not rule.schedule_expression:
            continue
        interval = _parse_rate_seconds(rule.schedule_expression)
        if interval is None:
            continue
        last = rule.last_fired_at
        if last is None or (now - last).total_seconds() >= interval:
            targets = db.query(EventTarget).filter(EventTarget.rule_id == rule.id).all()
            event_data = {"source": "aws.events", "detail-type": "Scheduled Event",
                          "rule": rule.name, "schedule": rule.schedule_expression}
            for t in targets:
                _fire_target(db, t, event_data)
            rule.last_fired_at = now
    db.commit()


def list_buses(db):
    return db.query(EventBus).order_by(EventBus.created_at.desc()).all()


def list_rules(db, bus_id):
    return db.query(EventRule).filter(EventRule.bus_id == bus_id).all()
