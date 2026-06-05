from pathlib import Path
from datetime import datetime
from cryptography.fernet import Fernet

from models.database import Secret, ActivityLog, gen_id

BASE_DIR = Path(__file__).parent.parent.parent
KEY_FILE = BASE_DIR / "data" / "secrets.key"
KEY_FILE.parent.mkdir(parents=True, exist_ok=True)


def _get_fernet() -> Fernet:
    if KEY_FILE.exists():
        key = KEY_FILE.read_bytes()
    else:
        key = Fernet.generate_key()
        KEY_FILE.write_bytes(key)
        KEY_FILE.chmod(0o600)
    return Fernet(key)


def _log(db, action, sid, sname, status, msg):
    db.add(ActivityLog(service="SecretsManager", action=action, resource_id=sid,
                       resource_name=sname, status=status, message=msg))
    db.commit()


def create_secret(db, name: str, value: str, description: str = "",
                  tags: dict | None = None) -> Secret:
    f = _get_fernet()
    encrypted = f.encrypt(value.encode()).decode()
    secret = Secret(
        id=gen_id("sec"), name=name, description=description,
        value_encrypted=encrypted, version=1, tags=tags or {},
    )
    db.add(secret)
    db.commit()
    db.refresh(secret)
    _log(db, "CreateSecret", secret.id, name, "success", f"Version 1 created")
    return secret


def update_secret(db, secret_id: str, value: str, description: str | None = None) -> Secret | None:
    secret = db.query(Secret).filter(Secret.id == secret_id).first()
    if not secret:
        return None
    f = _get_fernet()
    secret.value_encrypted = f.encrypt(value.encode()).decode()
    secret.version += 1
    secret.updated_at = datetime.utcnow()
    if description is not None:
        secret.description = description
    db.commit()
    db.refresh(secret)
    _log(db, "PutSecretValue", secret_id, secret.name, "success",
         f"Updated to version {secret.version}")
    return secret


def get_secret_value(db, secret_id: str) -> str | None:
    secret = db.query(Secret).filter(Secret.id == secret_id).first()
    if not secret:
        return None
    f = _get_fernet()
    return f.decrypt(secret.value_encrypted.encode()).decode()


def delete_secret(db, secret_id: str) -> bool:
    secret = db.query(Secret).filter(Secret.id == secret_id).first()
    if not secret:
        return False
    _log(db, "DeleteSecret", secret_id, secret.name, "success", "Deleted")
    db.delete(secret)
    db.commit()
    return True


def list_secrets(db):
    return db.query(Secret).order_by(Secret.name).all()
