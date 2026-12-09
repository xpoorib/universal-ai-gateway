import logging
from fastapi import APIRouter, Depends
from sqlalchemy import select, update, text
from .version import VERSION
from .db import database, User, Organization, Member, Session, APIKey, Audit, audit
from .security import Problem, identity, admin, roles
from .schemas import MemberInput, Branding
from .adapters import REGISTRY

log = logging.getLogger("gateway")

router = APIRouter()


@router.get("/api/audit", tags=["Administration"])
def audits(auth=Depends(admin), db=Depends(database)):
    return [
        {f: getattr(a, f) for f in ("id", "actor", "action", "resource", "created")}
        for a in db.scalars(
            select(Audit)
            .where(Audit.org_id == auth[0].org_id)
            .order_by(Audit.created.desc())
            .limit(200)
        )
    ]


@router.get("/api/members", tags=["Administration"])
def members(auth=Depends(identity), db=Depends(database)):
    return [
        {"id": u.id, "name": u.name, "email": u.email, "role": m.role}
        for m, u in db.execute(
            select(Member, User)
            .join(User, Member.user_id == User.id)
            .where(Member.org_id == auth[0].org_id)
        )
    ]


@router.post("/api/members", tags=["Administration"])
def add_member(data: MemberInput, auth=Depends(roles("owner")), db=Depends(database)):
    u = db.scalar(select(User).where(User.email == data.email.lower()))
    if not u:
        raise Problem(404, "user_not_found", "User must register before being added.")
    m = db.get(Member, (auth[0].org_id, u.id))
    if m and m.role == "owner":
        raise Problem(400, "owner_protected", "Owner role cannot be changed here.")
    if m:
        m.role = data.role
    else:
        db.add(Member(org_id=auth[0].org_id, user_id=u.id, role=data.role))
    audit(db, auth[0].org_id, auth[0].user_id, "member.assigned", u.id)
    db.commit()
    return {"ok": True}


@router.delete("/api/members/{id}", tags=["Administration"])
def remove_member(id: str, auth=Depends(roles("owner")), db=Depends(database)):
    m = db.get(Member, (auth[0].org_id, id))
    if not m or m.role == "owner":
        raise Problem(400, "member_protected", "Cannot remove this member.")
    db.delete(m)
    db.query(Session).filter(
        Session.user_id == id, Session.org_id == auth[0].org_id
    ).delete()
    db.execute(
        update(APIKey)
        .where(APIKey.user_id == id, APIKey.org_id == auth[0].org_id)
        .values(revoked=True)
    )
    audit(db, auth[0].org_id, auth[0].user_id, "member.removed", id)
    db.commit()
    return {"ok": True}


@router.get("/api/organizations", tags=["Administration"])
def organizations(auth=Depends(identity), db=Depends(database)):
    return [
        {"id": o.id, "name": o.name, "role": m.role}
        for o, m in db.execute(
            select(Organization, Member)
            .join(Member, Member.org_id == Organization.id)
            .where(Member.user_id == auth[0].user_id)
        )
    ]


@router.post("/api/organizations/{id}/switch", tags=["Administration"])
def switch_org(id: str, auth=Depends(identity), db=Depends(database)):
    if not db.get(Member, (id, auth[0].user_id)):
        raise Problem(403, "forbidden", "Membership required.")
    s = db.get(Session, auth[0].digest)
    s.org_id = id
    db.commit()
    return {"ok": True}


@router.put("/api/settings", tags=["Administration"])
def branding(data: Branding, auth=Depends(admin), db=Depends(database)):
    o = db.get(Organization, auth[0].org_id)
    o.branding = data.model_dump_json()
    audit(db, o.id, auth[0].user_id, "settings.updated")
    db.commit()
    return data


@router.get("/api/system", tags=["Administration"])
def system(auth=Depends(identity), db=Depends(database)):
    db.execute(text("SELECT 1"))
    return {
        "database": "healthy",
        "gateway": "healthy",
        "version": VERSION,
        "adapters": list(REGISTRY),
        "browser": {
            "status": "unsupported",
            "reason": "No authorized provider-specific browser adapter is installed. No sessions can be created.",
        },
        "edition": "community",
        "licensing": "No commercial entitlement is activated.",
    }
