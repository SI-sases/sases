"""Music host APIs: external instrument discovery only."""
from fastapi import APIRouter
from ..services import music_instrument_service

router = APIRouter(prefix="/music", tags=["music"])


@router.get("/midi-devices")
def list_midi_devices():
    from ..services import midi_device_service
    return {"devices": midi_device_service.list_devices()}


@router.get("/audio-devices")
def list_audio_devices():
    from ..services import audio_device_service
    return {"devices": audio_device_service.list_devices()}


@router.get("/instruments")
def list_instruments(limit: int = 200):
    return {"instruments": music_instrument_service.scan(limit=max(1, min(int(limit), 500)))}
