from fastapi import APIRouter
from ..services.edition import EDITION

router = APIRouter(tags=["edition"])


@router.get("/api/edition")
def get_edition():
    return {"edition": EDITION}
