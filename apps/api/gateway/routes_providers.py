import json
import logging
from fastapi import APIRouter, Depends
from sqlalchemy import select, update
from .db import database, Provider, APIKey, now, audit
from .security import Problem, encrypt, identity, admin
from .schemas import ProviderInput
from .adapters import adapter, safe_url, normalize

log = logging.getLogger("gateway")
from .services import owned, provider_view

router = APIRouter()


@router.get("/api/providers", tags=["Providers"])
def providers(auth=Depends(identity), db=Depends(database)):
    return [
        provider_view(p)
        for p in db.scalars(
            select(Provider)
            .where(Provider.org_id == auth[0].org_id)
            .order_by(Provider.created.desc())
        )
    ]


@router.post("/api/providers", tags=["Providers"], status_code=201)
async def add_provider(data: ProviderInput, auth=Depends(admin), db=Depends(database)):
    if data.kind == "openai":
        data.base_url = "https://api.openai.com/v1"
    if data.kind != "mock":
        if not data.api_key:
            raise Problem(400, "credential_required", "An API credential is required.")
        await safe_url(data.base_url)
    p = Provider(
        org_id=auth[0].org_id,
        owner_id=auth[0].user_id,
        name=data.name,
        kind=data.kind,
        base_url=data.base_url if data.kind != "mock" else "",
        credential=encrypt(data.api_key),
    )
    db.add(p)
    db.flush()
    audit(db, p.org_id, auth[0].user_id, "provider.created", p.id)
    db.commit()
    return provider_view(p)


@router.post("/api/providers/{id}/validate", tags=["Providers"])
async def validate_provider(id: str, auth=Depends(admin), db=Depends(database)):
    p = owned(db, Provider, id, auth[0].org_id)
    try:
        models = await adapter(p).models()
        if not models:
            raise Problem(502, "no_models", "Provider returned no models.")
        p.models = json.dumps(models)
        p.status = "connected"
    except Exception as exc:
        p.status = "error"
        p.models = "[]"
        p.last_checked = now()
        db.commit()
        raise normalize(exc)
    p.last_checked = now()
    audit(db, p.org_id, auth[0].user_id, "provider.validated", p.id)
    db.commit()
    return provider_view(p)


@router.delete("/api/providers/{id}", tags=["Providers"])
def disable_provider(id: str, auth=Depends(admin), db=Depends(database)):
    p = owned(db, Provider, id, auth[0].org_id)
    p.status = "disabled"
    p.credential = ""
    p.models = "[]"
    db.execute(update(APIKey).where(APIKey.provider_id == id).values(revoked=True))
    audit(db, p.org_id, auth[0].user_id, "provider.disabled", id)
    db.commit()
    return {"ok": True}
