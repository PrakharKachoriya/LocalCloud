import docker
import socket
import textwrap
from datetime import datetime
from pathlib import Path

from models.database import LoadBalancer, Instance, ActivityLog, gen_id, SessionLocal

BASE_DIR = Path(__file__).parent.parent.parent
NGINX_CONF_DIR = BASE_DIR / "data" / "nginx_configs"
NGINX_CONF_DIR.mkdir(parents=True, exist_ok=True)

LB_IMAGE = "nginx:alpine"


def _free_port(start=8200):
    import random
    for _ in range(100):
        port = random.randint(start, start + 800)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("No free port found")


def _nginx_conf(lb: LoadBalancer, targets: list[Instance]) -> str:
    algo_directive = {
        "least_conn": "least_conn;",
        "ip_hash": "ip_hash;",
        "round_robin": "",
    }.get(lb.algorithm, "")

    upstream_servers = "\n".join(
        f"        server {t.private_ip}:80;"
        for t in targets if t.private_ip
    ) or "        server 127.0.0.1:80;  # no targets — placeholder"

    return textwrap.dedent(f"""\
        events {{ worker_connections 1024; }}
        http {{
            upstream backend {{
                {algo_directive}
{upstream_servers}
            }}
            server {{
                listen 80;
                server_name _;
                location / {{
                    proxy_pass http://backend;
                    proxy_set_header Host $host;
                    proxy_set_header X-Real-IP $remote_addr;
                    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
                    proxy_connect_timeout 5s;
                    proxy_read_timeout 30s;
                }}
                location /health {{
                    return 200 'OK\\n';
                    add_header Content-Type text/plain;
                }}
            }}
        }}
    """)


def _write_conf(lb_id: str, conf: str) -> Path:
    path = NGINX_CONF_DIR / f"{lb_id}.conf"
    path.write_text(conf)
    return path


def _log(db, action, lb_id, lb_name, status, msg):
    db.add(ActivityLog(service="ELB", action=action, resource_id=lb_id,
                       resource_name=lb_name, status=status, message=msg))
    db.commit()


def create_lb(db, name: str, algorithm: str, vpc_id: str,
              target_instance_ids: list, scheme: str = "internet-facing") -> LoadBalancer:
    lb_id = gen_id("lb")
    host_port = _free_port()
    dns_name = f"{name}.localcloud.internal"
    lb = LoadBalancer(
        id=lb_id, name=name, algorithm=algorithm, scheme=scheme,
        vpc_id=vpc_id, target_instance_ids=target_instance_ids,
        listeners=[{"port": 80, "protocol": "HTTP"}],
        host_port=host_port, dns_name=dns_name, status="provisioning",
    )
    db.add(lb)
    db.commit()
    db.refresh(lb)
    _log(db, "CreateLoadBalancer", lb_id, name, "info", f"Provisioning LB on port {host_port}")
    return lb


def provision_lb_bg(lb_id: str):
    db = SessionLocal()
    try:
        lb = db.query(LoadBalancer).filter(LoadBalancer.id == lb_id).first()
        if not lb:
            return
        targets = db.query(Instance).filter(
            Instance.id.in_(lb.target_instance_ids or []),
            Instance.status == "running"
        ).all()

        conf = _nginx_conf(lb, targets)
        conf_path = _write_conf(lb_id, conf)

        client = docker.from_env()
        container_name = f"lc-lb-{lb_id}"

        try:
            old = client.containers.get(container_name)
            old.remove(force=True)
        except docker.errors.NotFound:
            pass

        # Pull nginx:alpine if not present (should be fast, it's tiny)
        try:
            client.images.get(LB_IMAGE)
        except docker.errors.ImageNotFound:
            client.images.pull(LB_IMAGE)

        container = client.containers.run(
            LB_IMAGE,
            name=container_name,
            detach=True,
            ports={"80/tcp": lb.host_port},
            volumes={str(conf_path): {"bind": "/etc/nginx/nginx.conf", "mode": "ro"}},
            network=_vpc_network(db, lb.vpc_id),
            restart_policy={"Name": "unless-stopped"},
            labels={"localcloud.managed": "true", "localcloud.lb": lb_id},
        )

        lb.container_id = container.id
        lb.status = "active"
        db.commit()
        _log(db, "CreateLoadBalancer", lb_id, lb.name, "success",
             f"Active on http://localhost:{lb.host_port}")
    except Exception as e:
        if lb := db.query(LoadBalancer).filter(LoadBalancer.id == lb_id).first():
            lb.status = "error"
            db.commit()
            _log(db, "CreateLoadBalancer", lb_id, lb.name, "error", str(e))
    finally:
        db.close()


def _vpc_network(db, vpc_id):
    from models.database import VPC
    vpc = db.query(VPC).filter(VPC.id == vpc_id).first()
    return vpc.network_name if vpc else "localcloud-default"


def update_lb_targets(lb_id: str):
    """Regenerate nginx config and reload the container."""
    db = SessionLocal()
    try:
        lb = db.query(LoadBalancer).filter(LoadBalancer.id == lb_id).first()
        if not lb or not lb.container_id:
            return
        targets = db.query(Instance).filter(
            Instance.id.in_(lb.target_instance_ids or []),
            Instance.status == "running"
        ).all()
        conf = _nginx_conf(lb, targets)
        _write_conf(lb_id, conf)

        client = docker.from_env()
        try:
            c = client.containers.get(lb.container_id)
            c.exec_run("nginx -s reload")
            _log(db, "UpdateLoadBalancer", lb_id, lb.name, "success",
                 f"Config reloaded — {len(targets)} target(s)")
        except docker.errors.NotFound:
            pass
    finally:
        db.close()


def delete_lb(db, lb_id: str):
    lb = db.query(LoadBalancer).filter(LoadBalancer.id == lb_id).first()
    if not lb:
        return False
    if lb.container_id:
        try:
            client = docker.from_env()
            c = client.containers.get(lb.container_id)
            c.remove(force=True)
        except Exception:
            pass
    conf_path = NGINX_CONF_DIR / f"{lb_id}.conf"
    conf_path.unlink(missing_ok=True)
    _log(db, "DeleteLoadBalancer", lb_id, lb.name, "success", "Deleted")
    db.delete(lb)
    db.commit()
    return True


def get_lb_health(lb) -> dict:
    if not lb.container_id:
        return {"status": "unknown", "targets": []}
    try:
        client = docker.from_env()
        c = client.containers.get(lb.container_id)
        return {"status": c.status, "targets": len(lb.target_instance_ids or [])}
    except Exception:
        return {"status": "stopped", "targets": 0}
