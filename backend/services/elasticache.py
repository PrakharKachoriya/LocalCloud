import subprocess
import threading
from models.database import CacheCluster, ActivityLog, gen_id, SessionLocal

NODE_TYPES = {
    "cache.t1.micro":  {"memory": "128m", "price_hr": 0.017},
    "cache.t1.small":  {"memory": "256m", "price_hr": 0.034},
    "cache.t1.medium": {"memory": "512m", "price_hr": 0.068},
    "cache.t1.large":  {"memory": "1g",   "price_hr": 0.136},
}

ENGINES = {
    "redis":     {"image": "redis:7-alpine",        "port": 6379,  "icon": "⚡", "label": "Redis 7"},
    "memcached": {"image": "memcached:1.6-alpine",  "port": 11211, "icon": "🗄️", "label": "Memcached 1.6"},
}


def _find_port(db, start=6300):
    used = {c.host_port for c in db.query(CacheCluster).filter(CacheCluster.host_port.isnot(None)).all()}
    port = start
    while port in used:
        port += 1
    return port


def _provision(cluster_id):
    db = SessionLocal()
    try:
        c = db.query(CacheCluster).filter(CacheCluster.id == cluster_id).first()
        if not c:
            return
        eng = ENGINES.get(c.engine, ENGINES["redis"])
        node = NODE_TYPES.get(c.node_type, NODE_TYPES["cache.t1.micro"])
        port = _find_port(db)
        name = f"lc-cache-{cluster_id}"
        cmd = [
            "docker", "run", "-d",
            f"--name={name}",
            f"--memory={node['memory']}",
            "--network=localcloud-default",
            "-p", f"{port}:{eng['port']}",
            eng["image"],
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            c.status = "error"
            db.commit()
            return
        c.container_id = r.stdout.strip()[:12]
        c.host_port = port
        c.endpoint = f"localhost:{port}"
        c.status = "available"
        db.commit()
    except Exception:
        try:
            cc = db.query(CacheCluster).filter(CacheCluster.id == cluster_id).first()
            if cc:
                cc.status = "error"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


def create_cluster(db, name, engine, node_type, num_nodes=1):
    if db.query(CacheCluster).filter(CacheCluster.name == name).first():
        raise ValueError(f"Cluster '{name}' already exists")
    if engine not in ENGINES:
        raise ValueError(f"Unknown engine: {engine}")
    c = CacheCluster(id=gen_id("cache"), name=name, engine=engine,
                     node_type=node_type, num_nodes=num_nodes, status="creating")
    db.add(c)
    db.add(ActivityLog(service="ElastiCache", action="CreateCluster", resource_id=c.id,
                       resource_name=name, status="success",
                       message=f"engine={engine} node_type={node_type}"))
    db.commit()
    db.refresh(c)
    threading.Thread(target=_provision, args=(c.id,), daemon=True).start()
    return c


def delete_cluster(db, cluster_id):
    c = db.query(CacheCluster).filter(CacheCluster.id == cluster_id).first()
    if not c:
        return False
    c.status = "deleting"
    db.commit()
    subprocess.run(["docker", "rm", "-f", f"lc-cache-{cluster_id}"],
                   capture_output=True, timeout=10)
    db.add(ActivityLog(service="ElastiCache", action="DeleteCluster", resource_id=cluster_id,
                       resource_name=c.name, status="success", message=""))
    db.delete(c)
    db.commit()
    return True


def list_clusters(db):
    return db.query(CacheCluster).order_by(CacheCluster.created_at.desc()).all()


def get_cluster(db, cluster_id):
    return db.query(CacheCluster).filter(CacheCluster.id == cluster_id).first()
