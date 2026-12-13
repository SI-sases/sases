"""Music host APIs: external instrument discovery only."""
from fastapi import APIRouter
from ..services import music_instrument_service

router = APIRouter(prefix="/music", tags=["music"])


@router.get("/instruments")
def list_instruments(limit: int = 200):
    return {"instruments": music_instrument_service.scan(limit=max(1, min(int(limit), 500)))}
