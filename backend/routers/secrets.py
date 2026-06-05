from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional

from models.database import get_db, Secret
from services.secrets import create_secret, update_secret, get_secret_value, delete_secret, list_secrets
from templates_config import templates

router = APIRouter(tags=["secrets"])


# ── HTML pages ────────────────────────────────────────────────────────────────

@router.get("")
async def secrets_page(request: Request, db: Session = Depends(get_db)):
    secrets = list_secrets(db)
    return templates.TemplateResponse(request, "secrets.html", {
        "secrets": secrets, "page": "secrets"
    })


# ── JSON API ──────────────────────────────────────────────────────────────────

class CreateSecretReq(BaseModel):
    name: str
    value: str
    description: str = ""
    tags: dict = {}


@router.post("/api/secrets")
async def api_create_secret(req: CreateSecretReq, db: Session = Depends(get_db)):
    try:
        secret = create_secret(db, req.name, req.value, req.description, req.tags)
        return {"success": True, "secret_id": secret.id}
    except Exception as e:
        return JSONResponse({"detail": str(e)}, status_code=400)


class UpdateSecretReq(BaseModel):
    value: str
    description: Optional[str] = None


@router.put("/api/secrets/{secret_id}")
async def api_update_secret(secret_id: str, req: UpdateSecretReq,
                             db: Session = Depends(get_db)):
    secret = update_secret(db, secret_id, req.value, req.description)
    if not secret:
        return JSONResponse({"detail": "not found"}, status_code=404)
    return {"success": True, "version": secret.version}


@router.get("/api/secrets/{secret_id}/value")
async def api_get_value(secret_id: str, db: Session = Depends(get_db)):
    value = get_secret_value(db, secret_id)
    if value is None:
        return JSONResponse({"detail": "not found"}, status_code=404)
    secret = db.query(Secret).filter(Secret.id == secret_id).first()
    return {"value": value, "version": secret.version}


@router.delete("/api/secrets/{secret_id}")
async def api_delete_secret(secret_id: str, db: Session = Depends(get_db)):
    ok = delete_secret(db, secret_id)
    return {"success": ok}
