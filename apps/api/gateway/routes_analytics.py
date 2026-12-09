import logging
from fastapi import APIRouter, Depends
from .db import database
from .security import identity

log = logging.getLogger("gateway")
from .services import usage_report

router = APIRouter()


@router.get("/api/usage", tags=["Analytics"])
def usage(
    days: int = 30,
    provider_id: str | None = None,
    auth=Depends(identity),
    db=Depends(database),
):
    return usage_report(
        db, auth[0].org_id, min(max(days, 1), 365), provider_id=provider_id
    )
