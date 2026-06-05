from fastapi import APIRouter, Request
from services.cost_explorer import calculate_costs
from templates_config import templates

router = APIRouter()


@router.get("/")
async def cost_page(request: Request):
    data = calculate_costs()
    return templates.TemplateResponse(request, "cost.html", {
        "data": data,
        "page": "cost",
    })


@router.get("/api/breakdown")
async def api_breakdown():
    return calculate_costs()
