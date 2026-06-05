from datetime import datetime
from pathlib import Path
from models.database import SSMParameter, ActivityLog, gen_id

BASE_DIR = Path(__file__).parent.parent.parent
KEY_FILE = BASE_DIR / "data" / "secrets.key"


def _fernet():
    from cryptography.fernet import Fernet
    if not KEY_FILE.exists():
        KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        KEY_FILE.write_bytes(Fernet.generate_key())
        KEY_FILE.chmod(0o600)
    return Fernet(KEY_FILE.read_bytes())


def put_parameter(db, name, value, param_type="String", description=""):
    stored = _fernet().encrypt(value.encode()).decode() if param_type == "SecureString" else value
    existing = db.query(SSMParameter).filter(SSMParameter.name == name).first()
    if existing:
        existing.value = stored
        existing.param_type = param_type
        existing.description = description or existing.description
        existing.version = (existing.version or 1) + 1
        existing.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(existing)
        return existing
    p = SSMParameter(id=gen_id("param"), name=name, param_type=param_type,
                     value=stored, description=description or "", version=1)
    db.add(p)
    db.add(ActivityLog(service="SSM", action="PutParameter", resource_id=p.id,
                       resource_name=name, status="success", message=f"type={param_type}"))
    db.commit()
    db.refresh(p)
    return p


def get_parameter(db, name, with_decryption=True):
    p = db.query(SSMParameter).filter(SSMParameter.name == name).first()
    if not p:
        return None
    value = p.value
    if p.param_type == "SecureString" and with_decryption:
        try:
            value = _fernet().decrypt(p.value.encode()).decode()
        except Exception:
            value = "***decryption-error***"
    return {
        "id": p.id, "name": p.name, "value": value,
        "type": p.param_type, "version": p.version,
        "description": p.description,
        "updated_at": p.updated_at.strftime("%Y-%m-%d %H:%M") if p.updated_at else "",
    }


def delete_parameter(db, name):
    p = db.query(SSMParameter).filter(SSMParameter.name == name).first()
    if not p:
        return False
    db.add(ActivityLog(service="SSM", action="DeleteParameter", resource_id=p.id,
                       resource_name=name, status="success", message=""))
    db.delete(p)
    db.commit()
    return True


def get_parameters_by_path(db, path):
    prefix = path.rstrip("/") + "/"
    params = db.query(SSMParameter).filter(SSMParameter.name.startswith(prefix)).all()
    return [get_parameter(db, p.name, with_decryption=False) for p in params]


def list_parameters(db):
    return db.query(SSMParameter).order_by(SSMParameter.name).all()
