import docker
from datetime import datetime
from threading import Thread
from models.database import AutoScalingGroup, ScalingActivity, Instance, ActivityLog, SessionLocal, gen_id
from services.compute import launch_instance, launch_docker_bg, terminate_instance


def check_all_asgs():
    db = SessionLocal()
    try:
        asgs = db.query(AutoScalingGroup).filter(AutoScalingGroup.status == "active").all()
        for asg in asgs:
            try:
                _evaluate_asg(db, asg)
            except Exception:
                pass
    finally:
        db.close()


def _evaluate_asg(db, asg):
    # Sync managed instance list — remove instances that no longer exist
    current_ids = list(asg.instance_ids or [])
    active = db.query(Instance).filter(
        Instance.id.in_(current_ids),
        Instance.status.in_(["running", "pending"])
    ).all()
    active_ids = [i.id for i in active]
    if set(active_ids) != set(current_ids):
        asg.instance_ids = active_ids
        db.commit()
    count = len(active_ids)

    # Enforce min/max boundaries first
    if count < asg.min_size:
        _scale_out(db, asg, f"count {count} < min_size {asg.min_size}")
        return
    if count > asg.max_size:
        _scale_in(db, asg, f"count {count} > max_size {asg.max_size}")
        return

    # Check cooldown before CPU-based scaling
    if asg.last_scaling_at:
        elapsed = (datetime.utcnow() - asg.last_scaling_at).total_seconds()
        if elapsed < asg.cooldown_seconds:
            return

    avg_cpu = _avg_cpu(active_ids)
    if avg_cpu is None:
        return
    if avg_cpu > asg.scale_out_cpu and count < asg.max_size:
        _scale_out(db, asg, f"CPU {avg_cpu:.1f}% > threshold {asg.scale_out_cpu}%")
    elif avg_cpu < asg.scale_in_cpu and count > asg.min_size:
        _scale_in(db, asg, f"CPU {avg_cpu:.1f}% < threshold {asg.scale_in_cpu}%")


def _avg_cpu(instance_ids):
    if not instance_ids:
        return None
    import docker as _docker
    client = _docker.from_env()
    cpus = []
    for iid in instance_ids:
        try:
            c = client.containers.get(f"lc-{iid}")
            s = c.stats(stream=False)
            cd = s["cpu_stats"]["cpu_usage"]["total_usage"] - s["precpu_stats"]["cpu_usage"]["total_usage"]
            sd = s["cpu_stats"]["system_cpu_usage"] - s["precpu_stats"]["system_cpu_usage"]
            nc = s["cpu_stats"].get("online_cpus") or len(s["cpu_stats"]["cpu_usage"].get("percpu_usage", [1]))
            cpus.append((cd / sd) * nc * 100 if sd > 0 else 0.0)
        except Exception:
            continue
    return sum(cpus) / len(cpus) if cpus else None


def _scale_out(db, asg, reason):
    inst = launch_instance(db, f"{asg.name}-{gen_id('i')[:6]}", asg.instance_type,
                           asg.image, asg.vpc_id, asg.security_group_ids)
    ids = list(asg.instance_ids or [])
    ids.append(inst.id)
    asg.instance_ids = ids
    asg.last_scaling_at = datetime.utcnow()
    db.add(ScalingActivity(asg_id=asg.id, activity_type="ScaleOut",
                           description=reason, instance_id=inst.id))
    db.commit()
    Thread(target=launch_docker_bg, args=(inst.id,), daemon=True).start()


def _scale_in(db, asg, reason):
    ids = list(asg.instance_ids or [])
    if not ids:
        return
    victim_id = ids[-1]
    try:
        terminate_instance(db, victim_id)
    except Exception:
        pass
    if victim_id in ids:
        ids.remove(victim_id)
    asg.instance_ids = ids
    asg.last_scaling_at = datetime.utcnow()
    db.add(ScalingActivity(asg_id=asg.id, activity_type="ScaleIn",
                           description=reason, instance_id=victim_id))
    db.commit()


def create_asg(db, name: str, min_size: int, max_size: int, desired_capacity: int,
               instance_type: str, image: str, vpc_id: str, security_group_ids: list,
               scale_out_cpu: int, scale_in_cpu: int, cooldown_seconds: int):
    asg = AutoScalingGroup(
        id=gen_id("asg"), name=name, min_size=min_size, max_size=max_size,
        desired_capacity=desired_capacity, instance_type=instance_type, image=image,
        vpc_id=vpc_id, security_group_ids=security_group_ids or [],
        scale_out_cpu=scale_out_cpu, scale_in_cpu=scale_in_cpu,
        cooldown_seconds=cooldown_seconds, instance_ids=[],
    )
    db.add(asg)
    db.commit()
    db.refresh(asg)
    db.add(ActivityLog(service="ASG", action="CreateAutoScalingGroup",
                       resource_id=asg.id, resource_name=name, status="success",
                       message=f"min={min_size} max={max_size} desired={desired_capacity}"))
    db.commit()
    return asg


def delete_asg(db, asg_id: str, terminate_instances: bool = False):
    asg = db.query(AutoScalingGroup).filter(AutoScalingGroup.id == asg_id).first()
    if not asg:
        return False
    if terminate_instances:
        for iid in list(asg.instance_ids or []):
            try:
                terminate_instance(db, iid)
            except Exception:
                pass
    from models.database import ScalingActivity as SA
    db.query(SA).filter(SA.asg_id == asg_id).delete()
    db.delete(asg)
    db.commit()
    return True
