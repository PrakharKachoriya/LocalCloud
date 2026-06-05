from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional

from models.database import get_db, DNSZone, DNSRecord
from services.dns import (create_zone, delete_zone, create_record, delete_record,
                           list_zones, list_records, get_hosts_file_path)
from templates_config import templates

router = APIRouter(tags=["dns"])


# ── HTML pages ────────────────────────────────────────────────────────────────

@router.get("")
async def dns_page(request: Request, db: Session = Depends(get_db)):
    zones = list_zones(db)
    zone_data = []
    for z in zones:
        records = list_records(db, z.id)
        zone_data.append({"zone": z, "records": records, "count": len(records)})
    hosts_path = str(get_hosts_file_path())
    return templates.TemplateResponse(request, "dns.html", {
        "zone_data": zone_data, "hosts_path": hosts_path, "page": "dns"
    })


@router.get("/zone/{zone_id}")
async def dns_zone_page(request: Request, zone_id: str, db: Session = Depends(get_db)):
    zone = db.query(DNSZone).filter(DNSZone.id == zone_id).first()
    if not zone:
        return JSONResponse({"error": "not found"}, status_code=404)
    records = list_records(db, zone_id)
    return templates.TemplateResponse(request, "dns_zone.html", {
        "zone": zone, "records": records, "page": "dns"
    })


# ── JSON API ──────────────────────────────────────────────────────────────────

class CreateZoneReq(BaseModel):
    name: str
    description: str = ""


@router.post("/api/zones")
async def api_create_zone(req: CreateZoneReq, db: Session = Depends(get_db)):
    zone = create_zone(db, req.name, req.description)
    return {"success": True, "zone_id": zone.id}


@router.delete("/api/zones/{zone_id}")
async def api_delete_zone(zone_id: str, db: Session = Depends(get_db)):
    ok = delete_zone(db, zone_id)
    return {"success": ok}


class CreateRecordReq(BaseModel):
    zone_id: str
    name: str
    record_type: str
    value: str
    ttl: int = 300


@router.post("/api/records")
async def api_create_record(req: CreateRecordReq, db: Session = Depends(get_db)):
    rec = create_record(db, req.zone_id, req.name, req.record_type, req.value, req.ttl)
    return {"success": True, "record_id": rec.id}


@router.delete("/api/records/{record_id}")
async def api_delete_record(record_id: str, db: Session = Depends(get_db)):
    ok = delete_record(db, record_id)
    return {"success": ok}


@router.get("/api/hosts-file")
async def api_hosts_file():
    path = get_hosts_file_path()
    if path.exists():
        return FileResponse(str(path), media_type="text/plain", filename="localcloud.hosts")
    return JSONResponse({"error": "file not generated yet"}, status_code=404)
