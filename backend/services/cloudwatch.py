import docker
from datetime import datetime, timedelta
from models.database import MetricPoint, Instance, SessionLocal


def collect_instance_metrics():
    """Collect Docker stats for all running instances. Called by background task."""
    db = SessionLocal()
    try:
        client = docker.from_env()
        instances = db.query(Instance).filter(Instance.status == "running").all()
        for inst in instances:
            try:
                container = client.containers.get(f"lc-{inst.id}")
                stats = container.stats(stream=False)

                cpu_delta = (stats["cpu_stats"]["cpu_usage"]["total_usage"]
                             - stats["precpu_stats"]["cpu_usage"]["total_usage"])
                sys_delta = (stats["cpu_stats"]["system_cpu_usage"]
                             - stats["precpu_stats"]["system_cpu_usage"])
                num_cpus = (stats["cpu_stats"].get("online_cpus")
                            or len(stats["cpu_stats"]["cpu_usage"].get("percpu_usage", [1])))
                cpu_pct = (cpu_delta / sys_delta) * num_cpus * 100.0 if sys_delta > 0 else 0.0
                mem_mb = stats["memory_stats"].get("usage", 0) / (1024 * 1024)
                net_in = sum(v.get("rx_bytes", 0) for v in stats.get("networks", {}).values()) / 1024
                net_out = sum(v.get("tx_bytes", 0) for v in stats.get("networks", {}).values()) / 1024

                now = datetime.utcnow()
                for name, val in [("CPUUtilization", cpu_pct), ("MemoryUsageMB", mem_mb),
                                   ("NetworkInKB", net_in), ("NetworkOutKB", net_out)]:
                    db.add(MetricPoint(resource_id=inst.id, resource_type="instance",
                                       metric_name=name, value=round(val, 2), collected_at=now))
                db.commit()
            except Exception:
                continue

        # Prune data older than 24h
        cutoff = datetime.utcnow() - timedelta(hours=24)
        db.query(MetricPoint).filter(MetricPoint.collected_at < cutoff).delete()
        db.commit()
    finally:
        db.close()


def get_metrics(resource_id: str, metric_name: str, hours: int = 1):
    db = SessionLocal()
    try:
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        points = db.query(MetricPoint).filter(
            MetricPoint.resource_id == resource_id,
            MetricPoint.metric_name == metric_name,
            MetricPoint.collected_at >= cutoff,
        ).order_by(MetricPoint.collected_at).all()
        return [{"t": p.collected_at.strftime("%H:%M:%S"), "v": p.value} for p in points]
    finally:
        db.close()


def get_latest_metrics(resource_id: str):
    """Return the most recent value for each metric."""
    db = SessionLocal()
    try:
        result = {}
        for metric in ["CPUUtilization", "MemoryUsageMB", "NetworkInKB", "NetworkOutKB"]:
            point = db.query(MetricPoint).filter(
                MetricPoint.resource_id == resource_id,
                MetricPoint.metric_name == metric,
            ).order_by(MetricPoint.collected_at.desc()).first()
            result[metric] = point.value if point else None
        return result
    finally:
        db.close()
