import docker
import random
from datetime import datetime
from sqlalchemy.orm import Session
from models.database import Instance, VPC, ActivityLog, gen_id

INSTANCE_TYPES = {
    "t1.nano":   {"cpu_quota": 10000,  "cpu_period": 100000, "memory": "128m", "vcpu": 0.1,  "price_hr": 0.0015},
    "t1.micro":  {"cpu_quota": 25000,  "cpu_period": 100000, "memory": "256m", "vcpu": 0.25, "price_hr": 0.0058},
    "t1.small":  {"cpu_quota": 50000,  "cpu_period": 100000, "memory": "512m", "vcpu": 0.5,  "price_hr": 0.023},
    "t1.medium": {"cpu_quota": 100000, "cpu_period": 100000, "memory": "1g",   "vcpu": 1.0,  "price_hr": 0.046},
    "t1.large":  {"cpu_quota": 200000, "cpu_period": 100000, "memory": "2g",   "vcpu": 2.0,  "price_hr": 0.093},
    "t1.xlarge": {"cpu_quota": 400000, "cpu_period": 100000, "memory": "4g",   "vcpu": 4.0,  "price_hr": 0.186},
}

IMAGES = {
    "ubuntu:22.04":     {"name": "Ubuntu 22.04 LTS",       "shell": "/bin/bash", "icon": "🐧"},
    "ubuntu:20.04":     {"name": "Ubuntu 20.04 LTS",       "shell": "/bin/bash", "icon": "🐧"},
    "debian:12":        {"name": "Debian 12 (Bookworm)",   "shell": "/bin/bash", "icon": "🌀"},
    "alpine:3.19":      {"name": "Alpine Linux 3.19",      "shell": "/bin/sh",   "icon": "🏔"},
    "amazonlinux:2":    {"name": "Amazon Linux 2",         "shell": "/bin/bash", "icon": "📦"},
    "nginx:alpine":     {"name": "Nginx on Alpine",        "shell": "/bin/sh",   "icon": "🌐"},
    "python:3.11-slim": {"name": "Python 3.11 Slim",       "shell": "/bin/bash", "icon": "🐍"},
    "node:18-alpine":   {"name": "Node.js 18 Alpine",      "shell": "/bin/sh",   "icon": "💚"},
}


def get_client():
    return docker.from_env()


def _rand_public_ip():
    return f"52.{random.randint(1,254)}.{random.randint(1,254)}.{random.randint(1,254)}"


def _log(db: Session, service, action, rid, rname, status="success", msg=""):
    db.add(ActivityLog(service=service, action=action, resource_id=rid,
                       resource_name=rname, status=status, message=msg))
    db.commit()


def launch_instance(db: Session, name: str, instance_type: str, image: str,
                    vpc_id: str = None, security_group_ids: list = None, key_pair: str = None):
    """Creates the DB record immediately (returns fast). Call launch_docker_bg() as a background task."""
    if instance_type not in INSTANCE_TYPES:
        raise ValueError(f"Unknown instance type: {instance_type}")
    if image not in IMAGES:
        raise ValueError(f"Unknown image: {image}")

    vpc = None
    if vpc_id:
        vpc = db.query(VPC).filter(VPC.id == vpc_id).first()
    if not vpc:
        vpc = db.query(VPC).filter(VPC.is_default == True).first()

    iid = gen_id("i")
    instance = Instance(
        id=iid, name=name, instance_type=instance_type,
        image=image, image_name=IMAGES[image]["name"],
        status="pending", vpc_id=vpc.id if vpc else None,
        public_ip=_rand_public_ip(), key_pair=key_pair,
        security_groups=security_group_ids or [],
    )
    db.add(instance)
    db.commit()
    return instance


def launch_docker_bg(instance_id: str):
    """Background task: pulls Docker image and starts container. Opens its own DB session."""
    from models.database import SessionLocal
    db = SessionLocal()
    try:
        instance = db.query(Instance).filter(Instance.id == instance_id).first()
        if not instance:
            return

        client = get_client()
        specs = INSTANCE_TYPES[instance.instance_type]

        network = None
        if instance.vpc_id:
            vpc = db.query(VPC).filter(VPC.id == instance.vpc_id).first()
            if vpc and vpc.network_name:
                try:
                    network = client.networks.get(vpc.network_name)
                except Exception:
                    pass

        try:
            # Pull image if not cached locally (this is the slow part)
            try:
                client.images.get(instance.image)
            except docker.errors.ImageNotFound:
                client.images.pull(instance.image)

            container = client.containers.run(
                instance.image,
                command="sleep infinity",
                name=f"lc-{instance_id}",
                detach=True,
                mem_limit=specs["memory"],
                cpu_quota=specs["cpu_quota"],
                cpu_period=specs["cpu_period"],
                network=network.name if network else None,
                hostname=instance.name,
                labels={"localcloud.instance_id": instance_id, "localcloud.managed": "true"},
                environment={"LC_INSTANCE_ID": instance_id, "HOSTNAME": instance.name},
            )

            container.reload()
            nets = container.attrs["NetworkSettings"]["Networks"]
            private_ip = ""
            if network and network.name in nets:
                private_ip = nets[network.name].get("IPAddress", "")
            if not private_ip:
                private_ip = nets.get("bridge", {}).get("IPAddress", "")

            instance.container_id = container.id
            instance.status = "running"
            instance.private_ip = private_ip
            instance.launched_at = datetime.utcnow()
            db.commit()
            _log(db, "EC2", "RunInstances", instance_id, instance.name)

        except Exception as e:
            instance.status = "error"
            db.commit()
            _log(db, "EC2", "RunInstances", instance_id, instance.name, "failed", str(e))
    finally:
        db.close()


def stop_instance(db: Session, instance_id: str):
    instance = db.query(Instance).filter(Instance.id == instance_id).first()
    if not instance:
        raise ValueError("Instance not found")
    try:
        get_client().containers.get(instance.container_id).stop(timeout=10)
        instance.status = "stopped"
        instance.stopped_at = datetime.utcnow()
        db.commit()
        _log(db, "EC2", "StopInstances", instance_id, instance.name)
    except Exception as e:
        _log(db, "EC2", "StopInstances", instance_id, instance.name, "failed", str(e))
        raise
    return instance


def start_instance(db: Session, instance_id: str):
    instance = db.query(Instance).filter(Instance.id == instance_id).first()
    if not instance:
        raise ValueError("Instance not found")
    try:
        get_client().containers.get(instance.container_id).start()
        instance.status = "running"
        instance.launched_at = datetime.utcnow()
        db.commit()
        _log(db, "EC2", "StartInstances", instance_id, instance.name)
    except Exception as e:
        _log(db, "EC2", "StartInstances", instance_id, instance.name, "failed", str(e))
        raise
    return instance


def terminate_instance(db: Session, instance_id: str):
    instance = db.query(Instance).filter(Instance.id == instance_id).first()
    if not instance:
        raise ValueError("Instance not found")
    if instance.container_id:
        try:
            get_client().containers.get(instance.container_id).remove(force=True)
        except Exception:
            pass
    instance.status = "terminated"
    db.commit()
    _log(db, "EC2", "TerminateInstances", instance_id, instance.name)
    return instance


def get_instance_logs(instance: Instance, lines: int = 100) -> str:
    if not instance.container_id:
        return ""
    try:
        return get_client().containers.get(instance.container_id).logs(
            tail=lines, timestamps=True
        ).decode("utf-8")
    except Exception as e:
        return f"[Error fetching logs: {e}]"


def get_instance_stats(instance: Instance) -> dict | None:
    if instance.status != "running" or not instance.container_id:
        return None
    try:
        container = get_client().containers.get(instance.container_id)
        s = container.stats(stream=False)

        cpu_delta = (s["cpu_stats"]["cpu_usage"]["total_usage"]
                     - s["precpu_stats"]["cpu_usage"]["total_usage"])
        sys_delta = (s["cpu_stats"].get("system_cpu_usage", 0)
                     - s["precpu_stats"].get("system_cpu_usage", 0))
        ncpu = s["cpu_stats"].get("online_cpus", 1)
        cpu_pct = (cpu_delta / sys_delta * ncpu * 100.0) if sys_delta > 0 else 0.0

        mem = s["memory_stats"]
        mem_usage = mem.get("usage", 0)
        mem_limit = mem.get("limit", 1)
        mem_pct = mem_usage / mem_limit * 100

        net_in = net_out = 0
        for iface in s.get("networks", {}).values():
            net_in += iface.get("rx_bytes", 0)
            net_out += iface.get("tx_bytes", 0)

        return {
            "cpu_pct": round(cpu_pct, 2),
            "mem_usage_mb": round(mem_usage / 1024 / 1024, 1),
            "mem_limit_mb": round(mem_limit / 1024 / 1024, 1),
            "mem_pct": round(mem_pct, 2),
            "net_in_mb": round(net_in / 1024 / 1024, 3),
            "net_out_mb": round(net_out / 1024 / 1024, 3),
        }
    except Exception:
        return None


def sync_states(db: Session):
    client = get_client()
    for inst in db.query(Instance).filter(Instance.status.in_(["running", "stopped", "pending"])).all():
        if not inst.container_id:
            continue
        try:
            state = client.containers.get(inst.container_id).attrs["State"]["Status"]
            if state == "running":
                inst.status = "running"
            elif state in ("exited", "dead"):
                inst.status = "stopped"
        except docker.errors.NotFound:
            inst.status = "terminated"
        except Exception:
            pass
    db.commit()
