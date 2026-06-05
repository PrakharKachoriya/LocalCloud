from pathlib import Path
from models.database import DNSZone, DNSRecord, ActivityLog, gen_id

BASE_DIR = Path(__file__).parent.parent.parent
DNS_DIR = BASE_DIR / "data" / "dns"
DNS_DIR.mkdir(parents=True, exist_ok=True)
HOSTS_FILE = DNS_DIR / "localcloud.hosts"


def _log(db, action, rid, rname, status, msg):
    db.add(ActivityLog(service="Route53", action=action, resource_id=rid,
                       resource_name=rname, status=status, message=msg))
    db.commit()


def create_zone(db, name: str, description: str = "") -> DNSZone:
    zone = DNSZone(id=gen_id("zone"), name=name.rstrip("."), description=description)
    db.add(zone)
    db.commit()
    db.refresh(zone)
    _log(db, "CreateHostedZone", zone.id, name, "success", f"Zone {name} created")
    _rebuild_hosts(db)
    return zone


def delete_zone(db, zone_id: str) -> bool:
    zone = db.query(DNSZone).filter(DNSZone.id == zone_id).first()
    if not zone:
        return False
    db.query(DNSRecord).filter(DNSRecord.zone_id == zone_id).delete()
    _log(db, "DeleteHostedZone", zone_id, zone.name, "success", "Deleted")
    db.delete(zone)
    db.commit()
    _rebuild_hosts(db)
    return True


def create_record(db, zone_id: str, name: str, record_type: str,
                  value: str, ttl: int = 300) -> DNSRecord:
    zone = db.query(DNSZone).filter(DNSZone.id == zone_id).first()
    fqdn = f"{name}.{zone.name}" if not name.endswith(zone.name) else name
    rec = DNSRecord(id=gen_id("rr"), zone_id=zone_id, name=fqdn,
                    record_type=record_type.upper(), value=value, ttl=ttl)
    db.add(rec)
    db.commit()
    db.refresh(rec)
    _log(db, "ChangeResourceRecordSets", rec.id, fqdn, "success",
         f"{record_type} {fqdn} → {value}")
    _rebuild_hosts(db)
    return rec


def delete_record(db, record_id: str) -> bool:
    rec = db.query(DNSRecord).filter(DNSRecord.id == record_id).first()
    if not rec:
        return False
    _log(db, "ChangeResourceRecordSets", rec.id, rec.name, "success",
         f"Deleted {rec.record_type} record {rec.name}")
    db.delete(rec)
    db.commit()
    _rebuild_hosts(db)
    return True


def _rebuild_hosts(db):
    """Write a /etc/hosts-compatible file for A + CNAME records."""
    lines = [
        "# LocalCloud DNS — generated file",
        "# Add the following to /etc/hosts or point dnsmasq at this file",
        "",
    ]
    records = db.query(DNSRecord).filter(
        DNSRecord.record_type.in_(["A", "CNAME"])
    ).all()
    for r in records:
        if r.record_type == "A":
            lines.append(f"{r.value:<20} {r.name}")
        else:
            lines.append(f"# CNAME  {r.name} → {r.value}")
    HOSTS_FILE.write_text("\n".join(lines) + "\n")
    return HOSTS_FILE


def get_hosts_file_path() -> Path:
    return HOSTS_FILE


def list_zones(db):
    return db.query(DNSZone).order_by(DNSZone.created_at).all()


def list_records(db, zone_id: str):
    return db.query(DNSRecord).filter(DNSRecord.zone_id == zone_id).order_by(DNSRecord.name).all()
