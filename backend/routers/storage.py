from fastapi import APIRouter, Request, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import Response, RedirectResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from models.database import get_db, Bucket, BucketObject
from services.storage import (
    create_bucket, delete_bucket, put_object, get_object,
    delete_object, list_objects, fmt_size,
)
from templates_config import templates

router = APIRouter()


class CreateBucketReq(BaseModel):
    name: str
    region: str = "local-1"
    is_public: bool = False


@router.get("/")
async def storage_page(request: Request, db: Session = Depends(get_db)):
    buckets = db.query(Bucket).order_by(Bucket.created_at.desc()).all()
    bucket_stats = {}
    for b in buckets:
        objs = db.query(BucketObject).filter(BucketObject.bucket_id == b.id).all()
        bucket_stats[b.id] = {
            "count": len(objs),
            "size": fmt_size(sum(o.size for o in objs)),
        }
    return templates.TemplateResponse(request, "storage.html", {
        "buckets": buckets,
        "bucket_stats": bucket_stats,
        "page": "storage",
    })


@router.get("/buckets/{name}")
async def bucket_detail(request: Request, name: str, prefix: str = "", db: Session = Depends(get_db)):
    bucket = db.query(Bucket).filter(Bucket.name == name).first()
    if not bucket:
        raise HTTPException(status_code=404, detail="Bucket not found")
    objects = list_objects(db, name, prefix)
    for o in objects:
        o._fmt_size = fmt_size(o.size)
    total_size = fmt_size(sum(o.size for o in objects))
    return templates.TemplateResponse(request, "bucket_detail.html", {
        "bucket": bucket,
        "objects": objects,
        "prefix": prefix,
        "total_size": total_size,
        "page": "storage",
    })


@router.post("/api/buckets")
async def api_create_bucket(req: CreateBucketReq, db: Session = Depends(get_db)):
    try:
        b = create_bucket(db, req.name, req.region, req.is_public)
        return {"success": True, "bucket_id": b.id, "name": b.name}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/buckets/{name}")
async def api_delete_bucket(name: str, force: bool = False, db: Session = Depends(get_db)):
    try:
        delete_bucket(db, name, force)
        return {"success": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/buckets/{name}/upload")
async def api_upload(name: str, file: UploadFile = File(...),
                     key: Optional[str] = Form(None), db: Session = Depends(get_db)):
    try:
        object_key = key or file.filename
        data = await file.read()
        obj = put_object(db, name, object_key, data, file.content_type or "application/octet-stream")
        return {"success": True, "key": obj.key, "size": obj.size, "etag": obj.etag}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/buckets/{name}/download/{key:path}")
async def api_download(name: str, key: str, db: Session = Depends(get_db)):
    try:
        data, ct = get_object(db, name, key)
        return Response(content=data, media_type=ct,
                        headers={"Content-Disposition": f'attachment; filename="{key.split("/")[-1]}"'})
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/api/buckets/{name}/objects/{key:path}")
async def api_delete_object(name: str, key: str, db: Session = Depends(get_db)):
    try:
        delete_object(db, name, key)
        return {"success": True}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
