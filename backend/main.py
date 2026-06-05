import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import docker as docker_sdk
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from models.database import Base, engine, SessionLocal, VPC, SecurityGroup, gen_id
from routers import dashboard, compute, storage, networking, loadbalancer, dns, secrets
from routers import rds as rds_router, autoscaling as asg_router, cloudwatch as cw_router
from routers import lambda_router, sqs_router, cost_router
from routers import sns_router, apigw_router, elasticache_router, parameter_store_router
from routers import ecs_router, eventbridge_router, cloudformation_router
from routers import iam_router, dynamodb_router, stepfunctions_router

BASE_DIR = Path(__file__).parent


def _init_defaults():
    db = SessionLocal()
    try:
        if db.query(VPC).filter(VPC.is_default == True).first():
            return
        client = docker_sdk.from_env()
        net_name = "localcloud-default"
        try:
            client.networks.get(net_name)
        except docker_sdk.errors.NotFound:
            client.networks.create(net_name, driver="bridge",
                                   labels={"localcloud.managed": "true", "localcloud.default": "true"})

        vpc_id = gen_id("vpc")
        db.add(VPC(id=vpc_id, name="default-vpc", cidr_block="172.20.0.0/16",
                   is_default=True, network_name=net_name, status="available"))
        db.add(SecurityGroup(
            id=gen_id("sg"), name="default", description="Default security group",
            vpc_id=vpc_id,
            inbound_rules=[
                {"protocol": "tcp", "port": "22",  "cidr": "0.0.0.0/0", "desc": "SSH"},
                {"protocol": "tcp", "port": "80",  "cidr": "0.0.0.0/0", "desc": "HTTP"},
                {"protocol": "tcp", "port": "443", "cidr": "0.0.0.0/0", "desc": "HTTPS"},
                {"protocol": "icmp","port": "-1",  "cidr": "0.0.0.0/0", "desc": "ICMP"},
            ],
            outbound_rules=[{"protocol": "all", "port": "all", "cidr": "0.0.0.0/0", "desc": "All outbound"}],
        ))
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _init_defaults()

    async def _metrics_loop():
        while True:
            await asyncio.sleep(60)
            try:
                from services.cloudwatch import collect_instance_metrics
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, collect_instance_metrics)
            except Exception:
                pass

    async def _asg_loop():
        while True:
            await asyncio.sleep(30)
            try:
                from services.autoscaling import check_all_asgs
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, check_all_asgs)
            except Exception:
                pass

    async def _eventbridge_loop():
        while True:
            await asyncio.sleep(60)
            try:
                from services.eventbridge import check_scheduled_rules
                from models.database import SessionLocal as _SL
                _db = _SL()
                try:
                    check_scheduled_rules(_db)
                finally:
                    _db.close()
            except Exception:
                pass

    async def _ecs_sync_loop():
        while True:
            await asyncio.sleep(30)
            try:
                from services.ecs import sync_task_statuses
                from models.database import SessionLocal as _SL
                _db = _SL()
                try:
                    sync_task_statuses(_db)
                finally:
                    _db.close()
            except Exception:
                pass

    t1 = asyncio.create_task(_metrics_loop())
    t2 = asyncio.create_task(_asg_loop())
    t3 = asyncio.create_task(_eventbridge_loop())
    t4 = asyncio.create_task(_ecs_sync_loop())
    yield
    t1.cancel()
    t2.cancel()
    t3.cancel()
    t4.cancel()


app = FastAPI(title="LocalCloud", lifespan=lifespan)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

app.include_router(dashboard.router)
app.include_router(compute.router, prefix="/compute")
app.include_router(storage.router, prefix="/storage")
app.include_router(networking.router, prefix="/networking")
app.include_router(loadbalancer.router, prefix="/loadbalancer")
app.include_router(dns.router, prefix="/dns")
app.include_router(secrets.router, prefix="/secrets")
app.include_router(rds_router.router, prefix="/rds")
app.include_router(asg_router.router, prefix="/autoscaling")
app.include_router(cw_router.router, prefix="/cloudwatch")
app.include_router(lambda_router.router, prefix="/lambda")
app.include_router(sqs_router.router, prefix="/sqs")
app.include_router(cost_router.router, prefix="/cost")
app.include_router(sns_router.router, prefix="/sns")
app.include_router(apigw_router.router, prefix="/apigateway")
app.include_router(elasticache_router.router, prefix="/elasticache")
app.include_router(parameter_store_router.router, prefix="/paramstore")
app.include_router(ecs_router.router, prefix="/ecs")
app.include_router(eventbridge_router.router, prefix="/eventbridge")
app.include_router(cloudformation_router.router, prefix="/cloudformation")
app.include_router(iam_router.router, prefix="/iam")
app.include_router(dynamodb_router.router, prefix="/dynamodb")
app.include_router(stepfunctions_router.router, prefix="/stepfunctions")

# Activity log page (standalone route)
from fastapi import Depends, Request
from models.database import get_db, ActivityLog as ALModel
from sqlalchemy.orm import Session
from templates_config import templates as _tmpl


@app.get("/activity")
async def activity_page(request: Request, db: Session = Depends(get_db)):
    logs = db.query(ALModel).order_by(ALModel.created_at.desc()).limit(200).all()
    return _tmpl.TemplateResponse(request, "activity.html", {
        "logs": logs, "page": "activity"
    })


# WebSocket terminal — uses subprocess + OS PTY for reliable interactive exec
@app.websocket("/ws/terminal/{instance_id}")
async def terminal_ws(websocket: WebSocket, instance_id: str):
    import pty, os as _os

    await websocket.accept()
    db = SessionLocal()
    proc = None
    master_fd = None

    try:
        from models.database import Instance
        inst = db.query(Instance).filter(Instance.id == instance_id).first()
        if not inst or inst.status != "running" or not inst.container_id:
            await websocket.send_text("\r\nInstance is not running.\r\n")
            return

        from services.compute import IMAGES
        shell = IMAGES.get(inst.image, {}).get("shell", "/bin/sh")
        container_name = f"lc-{instance_id}"

        # Open a real OS-level PTY pair; pass slave to docker exec so it sees a real TTY
        master_fd, slave_fd = pty.openpty()

        proc = await asyncio.create_subprocess_exec(
            "docker", "exec", "-it", container_name, shell,
            stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
            close_fds=True,
        )
        _os.close(slave_fd)  # parent keeps only the master end

        loop = asyncio.get_event_loop()

        async def pty_to_ws():
            while True:
                try:
                    data = await loop.run_in_executor(None, _os.read, master_fd, 4096)
                    if data:
                        await websocket.send_bytes(data)
                except (OSError, EOFError):
                    break

        async def ws_to_pty():
            while True:
                try:
                    msg = await websocket.receive()
                    data = msg.get("bytes") or msg.get("text", "").encode()
                    if data:
                        _os.write(master_fd, data if isinstance(data, bytes) else data.encode())
                except WebSocketDisconnect:
                    break
                except Exception:
                    break

        tasks = [asyncio.create_task(pty_to_ws()), asyncio.create_task(ws_to_pty())]
        _, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()

    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_text(f"\r\n[Terminal error: {e}]\r\n")
        except Exception:
            pass
    finally:
        db.close()
        if proc and proc.returncode is None:
            try:
                proc.terminate()
            except Exception:
                pass
        if master_fd is not None:
            try:
                _os.close(master_fd)
            except Exception:
                pass
        try:
            await websocket.close()
        except Exception:
            pass
