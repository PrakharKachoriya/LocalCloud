from datetime import datetime
from models.database import (
    Instance, RDSInstance, LoadBalancer, Bucket, BucketObject,
    AutoScalingGroup, SessionLocal
)
from services.compute import INSTANCE_TYPES
from services.rds import INSTANCE_CLASSES as RDS_CLASSES

LB_PRICE_HR = 0.008       # per LB per hour
S3_PRICE_GB_MONTH = 0.023  # per GB per month


def calculate_costs():
    """Return cost breakdown by service for all time."""
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        breakdown = {}

        # EC2 Instances
        ec2_total = 0.0
        instances = db.query(Instance).filter(Instance.status != "terminated").all()
        ec2_items = []
        for inst in instances:
            start = inst.launched_at or inst.created_at
            if not start:
                continue
            end = inst.stopped_at or now
            hours = max((end - start).total_seconds() / 3600, 0)
            price = INSTANCE_TYPES.get(inst.instance_type, {}).get("price_hr", 0)
            cost = hours * price
            ec2_total += cost
            ec2_items.append({
                "name": inst.name,
                "type": inst.instance_type,
                "hours": round(hours, 2),
                "cost": round(cost, 4),
                "status": inst.status,
            })
        breakdown["EC2"] = {"total": round(ec2_total, 4), "resources": ec2_items, "color": "#f97316"}

        # RDS Instances
        rds_total = 0.0
        rds_instances = db.query(RDSInstance).filter(RDSInstance.status != "deleting").all()
        rds_items = []
        for rds in rds_instances:
            start = rds.created_at
            if not start:
                continue
            hours = max((now - start).total_seconds() / 3600, 0)
            price = RDS_CLASSES.get(rds.instance_class, {}).get("price_hr", 0)
            cost = hours * price
            rds_total += cost
            rds_items.append({
                "name": rds.name,
                "engine": rds.engine,
                "class": rds.instance_class,
                "hours": round(hours, 2),
                "cost": round(cost, 4),
                "status": rds.status,
            })
        breakdown["RDS"] = {"total": round(rds_total, 4), "resources": rds_items, "color": "#3b82f6"}

        # Load Balancers
        lb_total = 0.0
        lbs = db.query(LoadBalancer).filter(LoadBalancer.status != "deleted").all()
        lb_items = []
        for lb in lbs:
            if not lb.created_at:
                continue
            hours = max((now - lb.created_at).total_seconds() / 3600, 0)
            cost = hours * LB_PRICE_HR
            lb_total += cost
            lb_items.append({
                "name": lb.name,
                "hours": round(hours, 2),
                "cost": round(cost, 4),
                "status": lb.status,
            })
        breakdown["ELB"] = {"total": round(lb_total, 4), "resources": lb_items, "color": "#10b981"}

        # S3 Storage
        s3_total = 0.0
        s3_items = []
        buckets = db.query(Bucket).all()
        for bucket in buckets:
            total_bytes = sum(
                obj.size for obj in
                db.query(BucketObject).filter(BucketObject.bucket_id == bucket.id).all()
            )
            gb = total_bytes / (1024 ** 3)
            cost = gb * S3_PRICE_GB_MONTH
            s3_total += cost
            s3_items.append({
                "name": bucket.name,
                "size_gb": round(gb, 4),
                "cost": round(cost, 6),
            })
        breakdown["S3"] = {"total": round(s3_total, 6), "resources": s3_items, "color": "#8b5cf6"}

        grand_total = sum(v["total"] for v in breakdown.values())

        # Compute monthly projection based on oldest resource's created_at
        oldest = None
        for inst in instances:
            t = inst.launched_at or inst.created_at
            if t and (oldest is None or t < oldest):
                oldest = t
        for rds in rds_instances:
            if rds.created_at and (oldest is None or rds.created_at < oldest):
                oldest = rds.created_at
        for lb in lbs:
            if lb.created_at and (oldest is None or lb.created_at < oldest):
                oldest = lb.created_at

        monthly_estimate = None
        if oldest:
            elapsed_hours = max((now - oldest).total_seconds() / 3600, 0.001)
            monthly_estimate = round(grand_total / elapsed_hours * 730, 4)

        return {
            "breakdown": breakdown,
            "grand_total": round(grand_total, 4),
            "monthly_estimate": monthly_estimate,
            "generated_at": now.strftime("%Y-%m-%d %H:%M UTC"),
        }
    finally:
        db.close()
