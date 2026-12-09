import logging
from fastapi import APIRouter, Depends
from sqlalchemy import select
from .db import database, APIKey, now, audit
from .security import Problem, digest, token, identity, writer
from .schemas import KeyInput

log = logging.getLogger("gateway")
from .services import key_view, new_key, editable_key

router = APIRouter()


@router.get("/api/keys", tags=["Keys"])
def keys(auth=Depends(identity), db=Depends(database)):
    query = select(APIKey).where(APIKey.org_id == auth[0].org_id)
    if auth[1].role not in ("owner", "administrator"):
        query = query.where(APIKey.user_id == auth[0].user_id)
    return [key_view(k) for k in db.scalars(query.order_by(APIKey.created.desc()))]


@router.post("/api/keys", tags=["Keys"], status_code=201)
def add_key(data: KeyInput, auth=Depends(writer), db=Depends(database)):
    k, raw = new_key(db, data, auth)
    db.commit()
    return {**key_view(k), "key": raw}


@router.delete("/api/keys/{id}", tags=["Keys"])
def revoke_key(id: str, auth=Depends(writer), db=Depends(database)):
    k = editable_key(db, id, auth)
    k.revoked = True
    audit(db, k.org_id, auth[0].user_id, "key.revoked", id)
    db.commit()
    return {"ok": True}


@router.post("/api/keys/{id}/rotate", tags=["Keys"])
def rotate_key(id: str, auth=Depends(writer), db=Depends(database)):
    k = editable_key(db, id, auth)
    if k.revoked or k.expires < now():
        raise Problem(400, "inactive_key", "Cannot rotate an inactive key.")
    # Rotation preserves the budget, expiration and fixed-window counters.
    raw = "uag_" + token()
    k.digest = digest(raw)
    k.prefix = raw[:12]
    audit(db, k.org_id, auth[0].user_id, "key.rotated", k.id)
    db.commit()
    return {**key_view(k), "key": raw}
