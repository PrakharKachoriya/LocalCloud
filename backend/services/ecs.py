import subprocess
import threading
from datetime import datetime
from models.database import ECSCluster, ECSTaskDefinition, ECSTask, ActivityLog, gen_id, SessionLocal


def create_cluster(db, name):
    if db.query(ECSCluster).filter(ECSCluster.name == name).first():
        raise ValueError(f"Cluster '{name}' already exists")
    c = ECSCluster(id=gen_id("ecs"), name=name, status="ACTIVE")
    db.add(c)
    db.add(ActivityLog(service="ECS", action="CreateCluster", resource_id=c.id,
                       resource_name=name, status="success", message=""))
    db.commit()
    db.refresh(c)
    return c


def delete_cluster(db, cluster_id):
    c = db.query(ECSCluster).filter(ECSCluster.id == cluster_id).first()
    if not c:
        return False
    running = db.query(ECSTask).filter(
        ECSTask.cluster_id == cluster_id, ECSTask.status == "RUNNING"
    ).all()
    for task in running:
        stop_task(db, task.id)
    db.add(ActivityLog(service="ECS", action="DeleteCluster", resource_id=cluster_id,
                       resource_name=c.name, status="success", message=""))
    db.delete(c)
    db.commit()
    return True


def register_task_definition(db, family, image, cpu="256", memory="512",
                              command=None, env_vars=None):
    rev = db.query(ECSTaskDefinition).filter(ECSTaskDefinition.family == family).count() + 1
    td = ECSTaskDefinition(
        id=gen_id("tdef"),
        family=family,
        revision=rev,
        cpu=str(cpu),
        memory=str(memory),
        image=image,
        command=command or [],
        env_vars=env_vars or {},
        status="ACTIVE",
    )
    db.add(td)
    db.add(ActivityLog(service="ECS", action="RegisterTaskDefinition", resource_id=td.id,
                       resource_name=f"{family}:{rev}", status="success",
                       message=f"image={image}"))
    db.commit()
    db.refresh(td)
    return td


def deregister_task_definition(db, task_def_id):
    td = db.query(ECSTaskDefinition).filter(ECSTaskDefinition.id == task_def_id).first()
    if not td:
        return False
    td.status = "INACTIVE"
    db.commit()
    return True


def _run_task_bg(task_id):
    db = SessionLocal()
    try:
        task = db.query(ECSTask).filter(ECSTask.id == task_id).first()
        if not task:
            return
        td = db.query(ECSTaskDefinition).filter(ECSTaskDefinition.id == task.task_def_id).first()
        if not td:
            task.status = "STOPPED"
            task.stop_code = "TaskDefinitionNotFound"
            db.commit()
            return

        cpu_count = int(td.cpu) / 1024.0
        mem_mb = int(td.memory)
        env_args = []
        for k, v in (td.env_vars or {}).items():
            env_args += ["-e", f"{k}={v}"]

        cmd_args = td.command if td.command else []
        container_name = f"lc-ecs-{task_id}"
        docker_cmd = [
            "docker", "run", "-d",
            f"--name={container_name}",
            f"--memory={mem_mb}m",
            f"--cpus={cpu_count}",
            "--network=localcloud-default",
        ] + env_args + [td.image] + cmd_args

        result = subprocess.run(docker_cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            task.status = "STOPPED"
            task.stop_code = "DockerRunFailed"
            task.stopped_at = datetime.utcnow()
            db.commit()
            return

        task.container_id = result.stdout.strip()[:12]
        task.status = "RUNNING"
        task.last_status = "RUNNING"
        task.started_at = datetime.utcnow()
        db.commit()
    except Exception as e:
        try:
            t = db.query(ECSTask).filter(ECSTask.id == task_id).first()
            if t:
                t.status = "STOPPED"
                t.stop_code = f"Error: {e}"
                t.stopped_at = datetime.utcnow()
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


def run_task(db, cluster_id, task_def_id):
    cluster = db.query(ECSCluster).filter(ECSCluster.id == cluster_id).first()
    if not cluster:
        raise ValueError("Cluster not found")
    td = db.query(ECSTaskDefinition).filter(ECSTaskDefinition.id == task_def_id).first()
    if not td:
        raise ValueError("Task definition not found")

    task = ECSTask(id=gen_id("task"), cluster_id=cluster_id, task_def_id=task_def_id,
                   status="PENDING", last_status="PENDING")
    db.add(task)
    db.add(ActivityLog(service="ECS", action="RunTask", resource_id=task.id,
                       resource_name=f"{td.family}:{td.revision}", status="success",
                       message=f"cluster={cluster.name}"))
    db.commit()
    db.refresh(task)
    threading.Thread(target=_run_task_bg, args=(task.id,), daemon=True).start()
    return task


def stop_task(db, task_id):
    task = db.query(ECSTask).filter(ECSTask.id == task_id).first()
    if not task:
        return False
    subprocess.run(["docker", "rm", "-f", f"lc-ecs-{task_id}"],
                   capture_output=True, timeout=10)
    task.status = "STOPPED"
    task.last_status = "STOPPED"
    task.stop_code = "UserInitiated"
    task.stopped_at = datetime.utcnow()
    db.commit()
    return True


def list_tasks(db, cluster_id):
    tasks = db.query(ECSTask).filter(ECSTask.cluster_id == cluster_id)\
              .order_by(ECSTask.created_at.desc()).all()
    result = []
    for t in tasks:
        td = db.query(ECSTaskDefinition).filter(ECSTaskDefinition.id == t.task_def_id).first()
        result.append({"task": t, "task_def": td})
    return result


def list_task_definitions(db):
    return db.query(ECSTaskDefinition).order_by(ECSTaskDefinition.created_at.desc()).all()


def sync_task_statuses(db):
    running = db.query(ECSTask).filter(ECSTask.status == "RUNNING").all()
    result = subprocess.run(["docker", "ps", "--format", "{{.Names}}"],
                             capture_output=True, text=True, timeout=10)
    active_names = set(result.stdout.splitlines())
    for task in running:
        if f"lc-ecs-{task.id}" not in active_names:
            task.status = "STOPPED"
            task.last_status = "STOPPED"
            task.stop_code = "ContainerStopped"
            task.stopped_at = datetime.utcnow()
    db.commit()


def list_clusters(db):
    return db.query(ECSCluster).order_by(ECSCluster.created_at.desc()).all()
