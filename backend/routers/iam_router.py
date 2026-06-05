from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, IAMUser, IAMGroup, IAMRole, IAMPolicy, IAMAttachment, IAMGroupMembership
from services.iam import (
    create_user, delete_user, get_secret_key, rotate_keys,
    create_group, delete_group, add_user_to_group, remove_user_from_group,
    create_role, delete_role,
    create_policy, delete_policy,
    attach_policy, detach_policy, get_attached_policies, get_group_members,
)
from templates_config import templates

router = APIRouter()


class CreateUserReq(BaseModel):
    username: str
    email: Optional[str] = ""


class CreateGroupReq(BaseModel):
    name: str
    description: Optional[str] = ""


class CreateRoleReq(BaseModel):
    name: str
    description: Optional[str] = ""
    trust_policy: Optional[dict] = None


class CreatePolicyReq(BaseModel):
    name: str
    description: Optional[str] = ""
    policy_document: Optional[str] = None


class AttachPolicyReq(BaseModel):
    entity_type: str
    entity_id: str
    policy_id: str


class GroupMemberReq(BaseModel):
    user_id: str


@router.get("/")
async def iam_page(request: Request, db: Session = Depends(get_db)):
    users = db.query(IAMUser).order_by(IAMUser.created_at.desc()).all()
    groups = db.query(IAMGroup).order_by(IAMGroup.created_at.desc()).all()
    roles = db.query(IAMRole).order_by(IAMRole.created_at.desc()).all()
    policies = db.query(IAMPolicy).order_by(IAMPolicy.created_at.desc()).all()
    return templates.TemplateResponse(request, "iam.html", {
        "users": users, "groups": groups, "roles": roles, "policies": policies, "page": "iam"
    })


@router.get("/users/{user_id}")
async def iam_user_detail(request: Request, user_id: str, db: Session = Depends(get_db)):
    user = db.query(IAMUser).filter(IAMUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    attached = get_attached_policies(db, "user", user_id)
    all_policies = db.query(IAMPolicy).all()
    memberships = db.query(IAMGroupMembership).filter(IAMGroupMembership.user_id == user_id).all()
    groups = [db.query(IAMGroup).filter(IAMGroup.id == m.group_id).first() for m in memberships]
    return templates.TemplateResponse(request, "iam_user_detail.html", {
        "user": user, "attached_policies": attached,
        "all_policies": all_policies, "groups": [g for g in groups if g], "page": "iam"
    })


@router.get("/roles/{role_id}")
async def iam_role_detail(request: Request, role_id: str, db: Session = Depends(get_db)):
    role = db.query(IAMRole).filter(IAMRole.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    attached = get_attached_policies(db, "role", role_id)
    all_policies = db.query(IAMPolicy).all()
    return templates.TemplateResponse(request, "iam_role_detail.html", {
        "role": role, "attached_policies": attached, "all_policies": all_policies, "page": "iam"
    })


# ── User APIs ─────────────────────────────────────────────────────────────────

@router.post("/api/users")
async def api_create_user(req: CreateUserReq, db: Session = Depends(get_db)):
    try:
        user, secret = create_user(db, req.username, req.email)
        return {"success": True, "user_id": user.id,
                "access_key_id": user.access_key_id,
                "secret_access_key": secret,
                "warning": "Save the secret key now — it cannot be retrieved again"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/users/{user_id}")
async def api_delete_user(user_id: str, db: Session = Depends(get_db)):
    if not delete_user(db, user_id):
        raise HTTPException(status_code=404, detail="User not found")
    return {"success": True}


@router.post("/api/users/{user_id}/rotate-keys")
async def api_rotate_keys(user_id: str, db: Session = Depends(get_db)):
    try:
        key_id, secret = rotate_keys(db, user_id)
        return {"success": True, "access_key_id": key_id, "secret_access_key": secret,
                "warning": "Save the secret key now — it cannot be retrieved again"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── Group APIs ────────────────────────────────────────────────────────────────

@router.post("/api/groups")
async def api_create_group(req: CreateGroupReq, db: Session = Depends(get_db)):
    try:
        g = create_group(db, req.name, req.description)
        return {"success": True, "group_id": g.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/groups/{group_id}")
async def api_delete_group(group_id: str, db: Session = Depends(get_db)):
    if not delete_group(db, group_id):
        raise HTTPException(status_code=404, detail="Group not found")
    return {"success": True}


@router.post("/api/groups/{group_id}/members")
async def api_add_member(group_id: str, req: GroupMemberReq, db: Session = Depends(get_db)):
    add_user_to_group(db, group_id, req.user_id)
    return {"success": True}


@router.delete("/api/groups/{group_id}/members/{user_id}")
async def api_remove_member(group_id: str, user_id: str, db: Session = Depends(get_db)):
    remove_user_from_group(db, group_id, user_id)
    return {"success": True}


# ── Role APIs ─────────────────────────────────────────────────────────────────

@router.post("/api/roles")
async def api_create_role(req: CreateRoleReq, db: Session = Depends(get_db)):
    try:
        r = create_role(db, req.name, req.description, req.trust_policy)
        return {"success": True, "role_id": r.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/roles/{role_id}")
async def api_delete_role(role_id: str, db: Session = Depends(get_db)):
    if not delete_role(db, role_id):
        raise HTTPException(status_code=404, detail="Role not found")
    return {"success": True}


# ── Policy APIs ───────────────────────────────────────────────────────────────

@router.post("/api/policies")
async def api_create_policy(req: CreatePolicyReq, db: Session = Depends(get_db)):
    try:
        p = create_policy(db, req.name, req.description, req.policy_document)
        return {"success": True, "policy_id": p.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/policies/{policy_id}")
async def api_delete_policy(policy_id: str, db: Session = Depends(get_db)):
    if not delete_policy(db, policy_id):
        raise HTTPException(status_code=404, detail="Policy not found")
    return {"success": True}


@router.post("/api/attach-policy")
async def api_attach(req: AttachPolicyReq, db: Session = Depends(get_db)):
    a = attach_policy(db, req.entity_type, req.entity_id, req.policy_id)
    return {"success": True, "attachment_id": a.id}


@router.delete("/api/attachments/{attachment_id}")
async def api_detach(attachment_id: int, db: Session = Depends(get_db)):
    if not detach_policy(db, attachment_id):
        raise HTTPException(status_code=404, detail="Attachment not found")
    return {"success": True}


@router.get("/api/users")
async def api_list_users(db: Session = Depends(get_db)):
    from services.iam import list_users
    users = list_users(db)
    return [{"id": u.id, "username": u.username, "email": u.email,
             "access_key_id": u.access_key_id, "status": u.status} for u in users]

@router.get("/api/groups")
async def api_list_groups(db: Session = Depends(get_db)):
    from services.iam import list_groups
    return [{"id": g.id, "name": g.name, "description": g.description} for g in list_groups(db)]

@router.get("/api/roles")
async def api_list_roles(db: Session = Depends(get_db)):
    from services.iam import list_roles
    return [{"id": r.id, "name": r.name, "description": r.description} for r in list_roles(db)]

@router.get("/api/policies")
async def api_list_policies(db: Session = Depends(get_db)):
    from services.iam import list_policies
    return [{"id": p.id, "name": p.name, "description": p.description} for p in list_policies(db)]

@router.get("/api/users/{user_id}/attachments")
async def api_user_attachments(user_id: str, db: Session = Depends(get_db)):
    from models.database import IAMAttachment
    attachments = db.query(IAMAttachment).filter(
        IAMAttachment.entity_type == 'user', IAMAttachment.entity_id == user_id
    ).all()
    return [{"id": a.id, "policy_id": a.policy_id} for a in attachments]
