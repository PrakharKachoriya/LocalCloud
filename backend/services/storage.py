import hashlib
import shutil
from pathlib import Path
from datetime import datetime
from sqlalchemy.orm import Session
from models.database import Bucket, BucketObject, ActivityLog, gen_id

DATA_DIR = Path(__file__).parent.parent.parent / "data" / "buckets"


def _bpath(name: str) -> Path:
    return DATA_DIR / name


def create_bucket(db: Session, name: str, region: str = "local-1", is_public: bool = False):
    if not name or len(name) < 3 or len(name) > 63:
        raise ValueError("Bucket name must be 3-63 characters")
    if db.query(Bucket).filter(Bucket.name == name).first():
        raise ValueError(f"Bucket '{name}' already exists")

    bucket = Bucket(id=gen_id("bkt"), name=name, region=region, is_public=is_public)
    db.add(bucket)
    _bpath(name).mkdir(parents=True, exist_ok=True)
    db.add(ActivityLog(service="S3", action="CreateBucket", resource_id=bucket.id, resource_name=name))
    db.commit()
    return bucket


def delete_bucket(db: Session, name: str, force: bool = False):
    bucket = db.query(Bucket).filter(Bucket.name == name).first()
    if not bucket:
        raise ValueError("Bucket not found")
    count = db.query(BucketObject).filter(BucketObject.bucket_id == bucket.id).count()
    if count > 0 and not force:
        raise ValueError(f"Bucket is not empty ({count} objects). Check 'force delete'.")
    db.query(BucketObject).filter(BucketObject.bucket_id == bucket.id).delete()
    db.delete(bucket)
    shutil.rmtree(_bpath(name), ignore_errors=True)
    db.add(ActivityLog(service="S3", action="DeleteBucket", resource_id=bucket.id, resource_name=name))
    db.commit()
    return True


def put_object(db: Session, bucket_name: str, key: str, data: bytes, content_type: str = "application/octet-stream"):
    bucket = db.query(Bucket).filter(Bucket.name == bucket_name).first()
    if not bucket:
        raise ValueError("Bucket not found")

    dest = _bpath(bucket_name) / key
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    etag = hashlib.md5(data).hexdigest()

    obj = db.query(BucketObject).filter(BucketObject.bucket_id == bucket.id, BucketObject.key == key).first()
    if obj:
        obj.size, obj.content_type, obj.etag, obj.created_at = len(data), content_type, etag, datetime.utcnow()
    else:
        obj = BucketObject(id=gen_id("obj"), bucket_id=bucket.id, key=key,
                           size=len(data), content_type=content_type, etag=etag)
        db.add(obj)
    db.commit()
    return obj


def get_object(db: Session, bucket_name: str, key: str):
    bucket = db.query(Bucket).filter(Bucket.name == bucket_name).first()
    if not bucket:
        raise ValueError("Bucket not found")
    obj = db.query(BucketObject).filter(BucketObject.bucket_id == bucket.id, BucketObject.key == key).first()
    if not obj:
        raise ValueError("Object not found")
    fpath = _bpath(bucket_name) / key
    if not fpath.exists():
        raise ValueError("Object file missing on disk")
    return fpath.read_bytes(), obj.content_type


def delete_object(db: Session, bucket_name: str, key: str):
    bucket = db.query(Bucket).filter(Bucket.name == bucket_name).first()
    if not bucket:
        raise ValueError("Bucket not found")
    obj = db.query(BucketObject).filter(BucketObject.bucket_id == bucket.id, BucketObject.key == key).first()
    if obj:
        db.delete(obj)
        fpath = _bpath(bucket_name) / key
        if fpath.exists():
            fpath.unlink()
        db.commit()
    return True


def list_objects(db: Session, bucket_name: str, prefix: str = ""):
    bucket = db.query(Bucket).filter(Bucket.name == bucket_name).first()
    if not bucket:
        raise ValueError("Bucket not found")
    q = db.query(BucketObject).filter(BucketObject.bucket_id == bucket.id)
    if prefix:
        q = q.filter(BucketObject.key.startswith(prefix))
    return q.order_by(BucketObject.key).all()


def fmt_size(b: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} TB"
