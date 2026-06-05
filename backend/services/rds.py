import docker
import socket
import random
from pathlib import Path
from datetime import datetime

from models.database import RDSInstance, ActivityLog, gen_id, SessionLocal

BASE_DIR = Path(__file__).parent.parent.parent

ENGINES = {
    "mysql":    {"name": "MySQL 8.0",       "image": "mysql:8.0",          "port": 3306, "icon": "🐬"},
    "postgres": {"name": "PostgreSQL 15",   "image": "postgres:15-alpine", "port": 5432, "icon": "🐘"},
    "redis":    {"name": "Redis 7",         "image": "redis:7-alpine",     "port": 6379, "icon": "⚡"},
    "mariadb":  {"name": "MariaDB 10.11",   "image": "mariadb:10.11",      "port": 3306, "icon": "🦭"},
}

INSTANCE_CLASSES = {
    "db.t1.micro":  {"vcpu": 0.25, "memory": "512m",  "price_hr": 0.017},
    "db.t1.small":  {"vcpu": 0.5,  "memory": "1g",    "price_hr": 0.034},
    "db.t1.medium": {"vcpu": 1.0,  "memory": "2g",    "price_hr": 0.068},
    "db.t1.large":  {"vcpu": 2.0,  "memory": "4g",    "price_hr": 0.136},
}


def _get_fernet():
    from cryptography.fernet import Fernet
    key_file = BASE_DIR / "data" / "secrets.key"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    if key_file.exists():
        key = key_file.read_bytes()
    else:
        key = Fernet.generate_key()
        key_file.write_bytes(key)
        key_file.chmod(0o600)
    return Fernet(key)


def _free_port(start=5400):
    """Find an available TCP port starting from start."""
    port = start
    while port < 6500:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("", port))
                return port
            except OSError:
                port += 1
    raise RuntimeError("No free port found in range 5400-6500")


def _env_vars(engine: str, db_name: str, username: str, password: str) -> dict:
    if engine == "mysql":
        return {
            "MYSQL_DATABASE": db_name,
            "MYSQL_USER": username,
            "MYSQL_PASSWORD": password,
            "MYSQL_ROOT_PASSWORD": password,
        }
    elif engine == "postgres":
        return {
            "POSTGRES_DB": db_name,
            "POSTGRES_USER": username,
            "POSTGRES_PASSWORD": password,
        }
    elif engine == "redis":
        return {}  # Redis doesn't need env vars for basic setup
    elif engine == "mariadb":
        return {
            "MYSQL_DATABASE": db_name,
            "MYSQL_USER": username,
            "MYSQL_PASSWORD": password,
            "MYSQL_ROOT_PASSWORD": password,
        }
    return {}


def _conn_strings(engine: str, host_port: int, db_name: str, username: str, password: str) -> dict:
    if engine == "mysql":
        return {
            "cli": f"mysql -h localhost -P {host_port} -u {username} -p{password} {db_name}",
            "url": f"mysql+pymysql://{username}:{password}@localhost:{host_port}/{db_name}",
        }
    elif engine == "postgres":
        return {
            "cli": f"psql -h localhost -p {host_port} -U {username} -d {db_name}",
            "url": f"postgresql://{username}:{password}@localhost:{host_port}/{db_name}",
        }
    elif engine == "redis":
        return {
            "cli": f"redis-cli -h localhost -p {host_port}",
            "url": f"redis://localhost:{host_port}/0",
        }
    elif engine == "mariadb":
        return {
            "cli": f"mysql -h localhost -P {host_port} -u {username} -p{password} {db_name}",
            "url": f"mysql+pymysql://{username}:{password}@localhost:{host_port}/{db_name}",
        }
    return {"cli": "", "url": ""}


def _log(db, action, rid, rname, status="success", msg=""):
    db.add(ActivityLog(service="RDS", action=action, resource_id=rid,
                       resource_name=rname, status=status, message=msg))
    db.commit()


def create_rds(db, name: str, engine: str, instance_class: str, db_name: str,
               master_username: str, master_password: str, vpc_id: str = None):
    if engine not in ENGINES:
        raise ValueError(f"Unknown engine: {engine}")
    if instance_class not in INSTANCE_CLASSES:
        raise ValueError(f"Unknown instance class: {instance_class}")

    f = _get_fernet()
    enc_password = f.encrypt(master_password.encode()).decode()

    rds_id = gen_id("rds")
    rds = RDSInstance(
        id=rds_id,
        name=name,
        engine=engine,
        engine_version=ENGINES[engine]["name"],
        instance_class=instance_class,
        status="creating",
        db_name=db_name,
        master_username=master_username,
        master_password_enc=enc_password,
        vpc_id=vpc_id,
        storage_gb=20,
    )
    db.add(rds)
    db.commit()
    db.refresh(rds)
    _log(db, "CreateDBInstance", rds_id, name, "success",
         f"engine={engine} class={instance_class}")
    return rds


def provision_rds_bg(rds_id: str):
    """Background task: pull image and start container. Opens its own DB session."""
    db = SessionLocal()
    try:
        rds = db.query(RDSInstance).filter(RDSInstance.id == rds_id).first()
        if not rds:
            return

        engine_info = ENGINES[rds.engine]
        specs = INSTANCE_CLASSES[rds.instance_class]

        # Decrypt password
        f = _get_fernet()
        password = f.decrypt(rds.master_password_enc.encode()).decode()

        # Ensure data volume directory exists
        data_dir = BASE_DIR / "data" / "rds" / rds_id
        data_dir.mkdir(parents=True, exist_ok=True)

        # Choose container mount path per engine
        mount_paths = {
            "mysql":    "/var/lib/mysql",
            "postgres": "/var/lib/postgresql/data",
            "redis":    "/data",
            "mariadb":  "/var/lib/mysql",
        }
        container_data_path = mount_paths.get(rds.engine, "/data")

        host_port = _free_port(5400)
        container_port = engine_info["port"]
        env = _env_vars(rds.engine, rds.db_name, rds.master_username, password)

        try:
            client = docker.from_env()

            # Pull image if not cached
            try:
                client.images.get(engine_info["image"])
            except docker.errors.ImageNotFound:
                client.images.pull(engine_info["image"])

            container = client.containers.run(
                engine_info["image"],
                name=f"lc-rds-{rds_id}",
                detach=True,
                environment=env,
                ports={f"{container_port}/tcp": host_port},
                mem_limit=specs["memory"],
                volumes={str(data_dir): {"bind": container_data_path, "mode": "rw"}},
                labels={"localcloud.rds_id": rds_id, "localcloud.managed": "true"},
            )

            rds.container_id = container.id
            rds.host_port = host_port
            rds.status = "available"
            rds.endpoint = f"localhost:{host_port}"
            db.commit()
            _log(db, "DBInstanceAvailable", rds_id, rds.name, "success",
                 f"container={container.short_id} port={host_port}")

        except Exception as e:
            rds.status = "error"
            db.commit()
            _log(db, "CreateDBInstance", rds_id, rds.name, "failed", str(e))
    finally:
        db.close()


def stop_rds(db, rds_id: str):
    rds = db.query(RDSInstance).filter(RDSInstance.id == rds_id).first()
    if not rds:
        raise ValueError("RDS instance not found")
    try:
        client = docker.from_env()
        client.containers.get(f"lc-rds-{rds_id}").stop(timeout=15)
        rds.status = "stopped"
        db.commit()
        _log(db, "StopDBInstance", rds_id, rds.name)
    except Exception as e:
        _log(db, "StopDBInstance", rds_id, rds.name, "failed", str(e))
        raise
    return rds


def start_rds(db, rds_id: str):
    rds = db.query(RDSInstance).filter(RDSInstance.id == rds_id).first()
    if not rds:
        raise ValueError("RDS instance not found")
    try:
        client = docker.from_env()
        client.containers.get(f"lc-rds-{rds_id}").start()
        rds.status = "available"
        db.commit()
        _log(db, "StartDBInstance", rds_id, rds.name)
    except Exception as e:
        _log(db, "StartDBInstance", rds_id, rds.name, "failed", str(e))
        raise
    return rds


def delete_rds(db, rds_id: str):
    rds = db.query(RDSInstance).filter(RDSInstance.id == rds_id).first()
    if not rds:
        raise ValueError("RDS instance not found")
    rds.status = "deleting"
    db.commit()
    try:
        client = docker.from_env()
        try:
            client.containers.get(f"lc-rds-{rds_id}").remove(force=True)
        except Exception:
            pass
        _log(db, "DeleteDBInstance", rds_id, rds.name)
        db.delete(rds)
        db.commit()
    except Exception as e:
        rds.status = "error"
        db.commit()
        _log(db, "DeleteDBInstance", rds_id, rds.name, "failed", str(e))
        raise
    return True
