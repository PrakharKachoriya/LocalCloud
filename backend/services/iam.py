import json
import secrets
import string
from pathlib import Path
from datetime import datetime
from models.database import (
    IAMUser, IAMGroup, IAMRole, IAMPolicy,
    IAMAttachment, IAMGroupMembership, ActivityLog, gen_id
)

KEY_FILE = Path(__file__).parent.parent.parent / "data" / "secrets.key"


def _fernet():
    from cryptography.fernet import Fernet
    if not KEY_FILE.exists():
        KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        KEY_FILE.write_bytes(Fernet.generate_key())
        KEY_FILE.chmod(0o600)
    return Fernet(KEY_FILE.read_bytes())


def _gen_key_id():
    return "LCIA" + "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(16))


def _gen_secret():
    return "".join(secrets.choice(string.ascii_letters + string.digits + "+/") for _ in range(40))


# ── Users ─────────────────────────────────────────────────────────────────────

def create_user(db, username, email=""):
    if db.query(IAMUser).filter(IAMUser.username == username).first():
        raise ValueError(f"User '{username}' already exists")
    key_id = _gen_key_id()
    secret = _gen_secret()
    user = IAMUser(
        id=gen_id("user"), username=username, email=email,
        access_key_id=key_id,
        secret_access_key_enc=_fernet().encrypt(secret.encode()).decode(),
        status="Active",
    )
    db.add(user)
    db.add(ActivityLog(service="IAM", action="CreateUser", resource_id=user.id,
                       resource_name=username, status="success", message=f"email={email}"))
    db.commit()
    db.refresh(user)
    return user, secret  # return plaintext secret only at creation


def delete_user(db, user_id):
    user = db.query(IAMUser).filter(IAMUser.id == user_id).first()
    if not user:
        return False
    db.query(IAMAttachment).filter(IAMAttachment.entity_id == user_id,
                                    IAMAttachment.entity_type == "user").delete()
    db.query(IAMGroupMembership).filter(IAMGroupMembership.user_id == user_id).delete()
    db.add(ActivityLog(service="IAM", action="DeleteUser", resource_id=user_id,
                       resource_name=user.username, status="success", message=""))
    db.delete(user)
    db.commit()
    return True


def get_secret_key(db, user_id):
    user = db.query(IAMUser).filter(IAMUser.id == user_id).first()
    if not user or not user.secret_access_key_enc:
        return None
    try:
        return _fernet().decrypt(user.secret_access_key_enc.encode()).decode()
    except Exception:
        return None


def rotate_keys(db, user_id):
    user = db.query(IAMUser).filter(IAMUser.id == user_id).first()
    if not user:
        raise ValueError("User not found")
    key_id = _gen_key_id()
    secret = _gen_secret()
    user.access_key_id = key_id
    user.secret_access_key_enc = _fernet().encrypt(secret.encode()).decode()
    db.commit()
    return key_id, secret


# ── Groups ────────────────────────────────────────────────────────────────────

def create_group(db, name, description=""):
    if db.query(IAMGroup).filter(IAMGroup.name == name).first():
        raise ValueError(f"Group '{name}' already exists")
    g = IAMGroup(id=gen_id("grp"), name=name, description=description or "")
    db.add(g)
    db.add(ActivityLog(service="IAM", action="CreateGroup", resource_id=g.id,
                       resource_name=name, status="success", message=""))
    db.commit()
    db.refresh(g)
    return g


def delete_group(db, group_id):
    g = db.query(IAMGroup).filter(IAMGroup.id == group_id).first()
    if not g:
        return False
    db.query(IAMAttachment).filter(IAMAttachment.entity_id == group_id,
                                    IAMAttachment.entity_type == "group").delete()
    db.query(IAMGroupMembership).filter(IAMGroupMembership.group_id == group_id).delete()
    db.delete(g)
    db.commit()
    return True


def add_user_to_group(db, group_id, user_id):
    existing = db.query(IAMGroupMembership).filter(
        IAMGroupMembership.group_id == group_id,
        IAMGroupMembership.user_id == user_id
    ).first()
    if existing:
        return existing
    m = IAMGroupMembership(group_id=group_id, user_id=user_id)
    db.add(m)
    db.commit()
    return m


def remove_user_from_group(db, group_id, user_id):
    m = db.query(IAMGroupMembership).filter(
        IAMGroupMembership.group_id == group_id,
        IAMGroupMembership.user_id == user_id
    ).first()
    if not m:
        return False
    db.delete(m)
    db.commit()
    return True


# ── Roles ─────────────────────────────────────────────────────────────────────

def create_role(db, name, description="", trust_policy=None):
    if db.query(IAMRole).filter(IAMRole.name == name).first():
        raise ValueError(f"Role '{name}' already exists")
    r = IAMRole(id=gen_id("role"), name=name, description=description or "",
                trust_policy=trust_policy or {"Service": "lambda.amazonaws.com"})
    db.add(r)
    db.add(ActivityLog(service="IAM", action="CreateRole", resource_id=r.id,
                       resource_name=name, status="success", message=""))
    db.commit()
    db.refresh(r)
    return r


def delete_role(db, role_id):
    r = db.query(IAMRole).filter(IAMRole.id == role_id).first()
    if not r:
        return False
    db.query(IAMAttachment).filter(IAMAttachment.entity_id == role_id,
                                    IAMAttachment.entity_type == "role").delete()
    db.delete(r)
    db.commit()
    return True


# ── Policies ──────────────────────────────────────────────────────────────────

def create_policy(db, name, description="", policy_document=None):
    if db.query(IAMPolicy).filter(IAMPolicy.name == name).first():
        raise ValueError(f"Policy '{name}' already exists")
    doc = policy_document or json.dumps({
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]
    }, indent=2)
    p = IAMPolicy(id=gen_id("pol"), name=name, description=description or "",
                  policy_document=doc if isinstance(doc, str) else json.dumps(doc, indent=2))
    db.add(p)
    db.add(ActivityLog(service="IAM", action="CreatePolicy", resource_id=p.id,
                       resource_name=name, status="success", message=""))
    db.commit()
    db.refresh(p)
    return p


def delete_policy(db, policy_id):
    p = db.query(IAMPolicy).filter(IAMPolicy.id == policy_id).first()
    if not p:
        return False
    db.query(IAMAttachment).filter(IAMAttachment.policy_id == policy_id).delete()
    db.delete(p)
    db.commit()
    return True


# ── Attachments ───────────────────────────────────────────────────────────────

def attach_policy(db, entity_type, entity_id, policy_id):
    existing = db.query(IAMAttachment).filter(
        IAMAttachment.entity_type == entity_type,
        IAMAttachment.entity_id == entity_id,
        IAMAttachment.policy_id == policy_id
    ).first()
    if existing:
        return existing
    a = IAMAttachment(entity_type=entity_type, entity_id=entity_id, policy_id=policy_id)
    db.add(a)
    db.commit()
    return a


def detach_policy(db, attachment_id):
    a = db.query(IAMAttachment).filter(IAMAttachment.id == attachment_id).first()
    if not a:
        return False
    db.delete(a)
    db.commit()
    return True


def get_attached_policies(db, entity_type, entity_id):
    attachments = db.query(IAMAttachment).filter(
        IAMAttachment.entity_type == entity_type,
        IAMAttachment.entity_id == entity_id
    ).all()
    result = []
    for a in attachments:
        p = db.query(IAMPolicy).filter(IAMPolicy.id == a.policy_id).first()
        if p:
            result.append({"attachment": a, "policy": p})
    return result


def get_group_members(db, group_id):
    memberships = db.query(IAMGroupMembership).filter(
        IAMGroupMembership.group_id == group_id
    ).all()
    result = []
    for m in memberships:
        u = db.query(IAMUser).filter(IAMUser.id == m.user_id).first()
        if u:
            result.append(u)
    return result


def list_users(db):
    return db.query(IAMUser).order_by(IAMUser.created_at.desc()).all()


def list_groups(db):
    return db.query(IAMGroup).order_by(IAMGroup.created_at.desc()).all()


def list_roles(db):
    return db.query(IAMRole).order_by(IAMRole.created_at.desc()).all()


def list_policies(db):
    return db.query(IAMPolicy).order_by(IAMPolicy.created_at.desc()).all()
