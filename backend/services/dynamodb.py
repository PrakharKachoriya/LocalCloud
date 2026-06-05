import json
from datetime import datetime
from models.database import DynamoTable, DynamoItem, ActivityLog, gen_id


def create_table(db, name, partition_key, partition_key_type="S",
                 sort_key=None, sort_key_type=None,
                 billing_mode="PAY_PER_REQUEST",
                 read_capacity=5, write_capacity=5):
    if db.query(DynamoTable).filter(DynamoTable.name == name).first():
        raise ValueError(f"Table '{name}' already exists")
    t = DynamoTable(
        id=gen_id("ddb"),
        name=name,
        partition_key=partition_key,
        partition_key_type=partition_key_type,
        sort_key=sort_key,
        sort_key_type=sort_key_type,
        billing_mode=billing_mode,
        read_capacity=read_capacity,
        write_capacity=write_capacity,
        status="ACTIVE",
        item_count=0,
    )
    db.add(t)
    db.add(ActivityLog(service="DynamoDB", action="CreateTable", resource_id=t.id,
                       resource_name=name, status="success",
                       message=f"pk={partition_key} sk={sort_key or 'none'}"))
    db.commit()
    db.refresh(t)
    return t


def delete_table(db, table_id):
    t = db.query(DynamoTable).filter(DynamoTable.id == table_id).first()
    if not t:
        return False
    db.query(DynamoItem).filter(DynamoItem.table_id == table_id).delete()
    db.add(ActivityLog(service="DynamoDB", action="DeleteTable", resource_id=table_id,
                       resource_name=t.name, status="success", message=""))
    db.delete(t)
    db.commit()
    return True


def put_item(db, table_id, item_data):
    """Upsert an item. item_data must include the partition key attribute."""
    t = db.query(DynamoTable).filter(DynamoTable.id == table_id).first()
    if not t:
        raise ValueError("Table not found")
    pk_val = str(item_data.get(t.partition_key, ""))
    if not pk_val:
        raise ValueError(f"Item must include partition key '{t.partition_key}'")
    sk_val = str(item_data.get(t.sort_key, "")) if t.sort_key else None

    # Find existing item
    query = db.query(DynamoItem).filter(
        DynamoItem.table_id == table_id,
        DynamoItem.pk_value == pk_val,
    )
    if t.sort_key:
        query = query.filter(DynamoItem.sk_value == sk_val)
    existing = query.first()

    if existing:
        existing.attributes = item_data
        existing.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(existing)
        return existing
    else:
        item = DynamoItem(table_id=table_id, pk_value=pk_val, sk_value=sk_val,
                          attributes=item_data)
        db.add(item)
        t.item_count = (t.item_count or 0) + 1
        db.commit()
        db.refresh(item)
        return item


def get_item(db, table_id, pk_val, sk_val=None):
    t = db.query(DynamoTable).filter(DynamoTable.id == table_id).first()
    if not t:
        return None
    query = db.query(DynamoItem).filter(
        DynamoItem.table_id == table_id,
        DynamoItem.pk_value == str(pk_val),
    )
    if t.sort_key and sk_val is not None:
        query = query.filter(DynamoItem.sk_value == str(sk_val))
    return query.first()


def delete_item(db, table_id, pk_val, sk_val=None):
    item = get_item(db, table_id, pk_val, sk_val)
    if not item:
        return False
    t = db.query(DynamoTable).filter(DynamoTable.id == table_id).first()
    if t:
        t.item_count = max(0, (t.item_count or 1) - 1)
    db.delete(item)
    db.commit()
    return True


def query_items(db, table_id, pk_val, sk_prefix=None, limit=50):
    """Query items by partition key, optionally filter by sort key prefix."""
    items = db.query(DynamoItem).filter(
        DynamoItem.table_id == table_id,
        DynamoItem.pk_value == str(pk_val),
    )
    if sk_prefix:
        items = items.filter(DynamoItem.sk_value.startswith(sk_prefix))
    return items.order_by(DynamoItem.sk_value).limit(limit).all()


def scan_items(db, table_id, filter_attr=None, filter_value=None, limit=100):
    """Scan all items, optionally filter by attribute value."""
    items = db.query(DynamoItem).filter(DynamoItem.table_id == table_id).limit(limit).all()
    if filter_attr and filter_value is not None:
        items = [i for i in items if str(i.attributes.get(filter_attr, "")) == str(filter_value)]
    return items


def list_tables(db):
    return db.query(DynamoTable).order_by(DynamoTable.created_at.desc()).all()


def describe_table(db, table_id):
    return db.query(DynamoTable).filter(DynamoTable.id == table_id).first()
