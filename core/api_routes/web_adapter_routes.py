from fastapi import APIRouter, HTTPException
from core.services import web_adapter_service

router = APIRouter(prefix="/web-adapters", tags=["web-adapters"])


@router.get("")
def list_adapters():
    return {"adapters": web_adapter_service.list_adapters()}


@router.get("/match")
def match_adapter(url: str):
    adapter = web_adapter_service.match_adapter(url)
    if not adapter:
        raise HTTPException(404, "no adapter for url")
    return adapter


@router.get("/{adapter_id}")
def get_adapter(adapter_id: str):
    adapter = web_adapter_service.get_adapter(adapter_id)
    if not adapter:
        raise HTTPException(404, "adapter not found")
    return adapter
