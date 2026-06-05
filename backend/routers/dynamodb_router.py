import json
from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, Dict, Any

from models.database import get_db, DynamoTable, DynamoItem
from services.dynamodb import (
    create_table, delete_table, put_item, get_item, delete_item,
    query_items, scan_items, list_tables, describe_table,
)
from templates_config import templates

router = APIRouter()


class CreateTableReq(BaseModel):
    name: str
    partition_key: str
    partition_key_type: Optional[str] = "S"
    sort_key: Optional[str] = None
    sort_key_type: Optional[str] = None
    billing_mode: Optional[str] = "PAY_PER_REQUEST"
    read_capacity: Optional[int] = 5
    write_capacity: Optional[int] = 5


class PutItemReq(BaseModel):
    item: Dict[str, Any]


class GetItemReq(BaseModel):
    pk_value: str
    sk_value: Optional[str] = None


class DeleteItemReq(BaseModel):
    pk_value: str
    sk_value: Optional[str] = None


class QueryReq(BaseModel):
    pk_value: str
    sk_prefix: Optional[str] = None
    limit: Optional[int] = 50


class ScanReq(BaseModel):
    filter_attr: Optional[str] = None
    filter_value: Optional[str] = None
    limit: Optional[int] = 100


@router.get("/")
async def ddb_page(request: Request, db: Session = Depends(get_db)):
    tables = list_tables(db)
    return templates.TemplateResponse(request, "dynamodb.html", {
        "tables": tables, "page": "dynamodb"
    })


@router.get("/{table_id}")
async def ddb_detail(request: Request, table_id: str, db: Session = Depends(get_db)):
    table = describe_table(db, table_id)
    if not table:
        raise HTTPException(status_code=404, detail="Table not found")
    items = scan_items(db, table_id, limit=50)
    return templates.TemplateResponse(request, "dynamodb_detail.html", {
        "table": table, "items": items, "page": "dynamodb"
    })


@router.post("/api/tables")
async def api_create_table(req: CreateTableReq, db: Session = Depends(get_db)):
    try:
        t = create_table(db, req.name, req.partition_key, req.partition_key_type,
                         req.sort_key, req.sort_key_type, req.billing_mode,
                         req.read_capacity, req.write_capacity)
        return {"success": True, "table_id": t.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/tables/{table_id}")
async def api_delete_table(table_id: str, db: Session = Depends(get_db)):
    if not delete_table(db, table_id):
        raise HTTPException(status_code=404, detail="Table not found")
    return {"success": True}


@router.post("/api/tables/{table_id}/items")
async def api_put_item(table_id: str, req: PutItemReq, db: Session = Depends(get_db)):
    try:
        item = put_item(db, table_id, req.item)
        return {"success": True, "item_id": item.id}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/tables/{table_id}/get-item")
async def api_get_item(table_id: str, req: GetItemReq, db: Session = Depends(get_db)):
    item = get_item(db, table_id, req.pk_value, req.sk_value)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return {"item": item.attributes, "created_at": str(item.created_at)}


@router.post("/api/tables/{table_id}/delete-item")
async def api_delete_item(table_id: str, req: DeleteItemReq, db: Session = Depends(get_db)):
    if not delete_item(db, table_id, req.pk_value, req.sk_value):
        raise HTTPException(status_code=404, detail="Item not found")
    return {"success": True}


@router.post("/api/tables/{table_id}/query")
async def api_query(table_id: str, req: QueryReq, db: Session = Depends(get_db)):
    items = query_items(db, table_id, req.pk_value, req.sk_prefix, req.limit)
    return {"items": [{"id": i.id, "pk": i.pk_value, "sk": i.sk_value,
                       "attributes": i.attributes} for i in items], "count": len(items)}


@router.post("/api/tables/{table_id}/scan")
async def api_scan(table_id: str, req: ScanReq, db: Session = Depends(get_db)):
    items = scan_items(db, table_id, req.filter_attr, req.filter_value, req.limit)
    return {"items": [{"id": i.id, "pk": i.pk_value, "sk": i.sk_value,
                       "attributes": i.attributes} for i in items], "count": len(items)}


@router.get("/api/tables/{table_id}/items")
async def api_list_items(table_id: str, db: Session = Depends(get_db)):
    items = scan_items(db, table_id, limit=100)
    return {"items": [{"id": i.id, "pk": i.pk_value, "sk": i.sk_value,
                       "attributes": i.attributes} for i in items]}


@router.get("/api/tables")
async def api_list_tables(db: Session = Depends(get_db)):
    tables = list_tables(db)
    return [{"id": t.id, "name": t.name, "partition_key": t.partition_key,
             "sort_key": t.sort_key, "status": t.status, "item_count": t.item_count,
             "created_at": str(t.created_at)} for t in tables]
