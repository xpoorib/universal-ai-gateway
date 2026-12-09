import json
import logging
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .config import settings
from .db import database, User, Organization, Member, Session, Reset, now, audit
from .security import Problem, digest, token, hasher, verify, identity
from .schemas import Register, Login, ResetComplete

log = logging.getLogger("gateway")
from .services import throttle, create_session

router = APIRouter()

DUMMY_HASH = hasher.hash(token())


@router.post("/api/auth/register", tags=["Authentication"], status_code=201)
def register(
    data: Register, request: Request, response: Response, db=Depends(database)
):
    if not settings().registration_enabled:
        raise Problem(403, "registration_disabled", "Registration is disabled.")
    throttle(db, "register:" + request.client.host, 5)
    user = User(
        email=data.email.lower(), name=data.name, password=hasher.hash(data.password)
    )
    org = Organization(name=data.organization)
    db.add_all([user, org])
    try:
        db.flush()
        db.add(Member(user_id=user.id, org_id=org.id, role="owner"))
        audit(db, org.id, user.id, "user.registered")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise Problem(
            409, "registration_failed", "Unable to register with these details."
        )
    return create_session(db, user, org.id, response)


@router.post("/api/auth/login", tags=["Authentication"])
def login(data: Login, request: Request, response: Response, db=Depends(database)):
    throttle(db, "login-ip:" + request.client.host, 30)
    throttle(db, "login-user:" + data.email.lower(), 10)
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    valid = verify(data.password, user.password if user else DUMMY_HASH)
    if not user or not valid:
        raise Problem(401, "invalid_credentials", "Invalid email or password.")
    member = db.scalar(select(Member).where(Member.user_id == user.id))
    if not member:
        raise Problem(403, "forbidden", "No organization membership.")
    audit(db, member.org_id, user.id, "user.login")
    return create_session(db, user, member.org_id, response)


@router.get("/api/auth/me", tags=["Authentication"])
def me(auth=Depends(identity), db=Depends(database)):
    s, m = auth
    u = db.get(User, s.user_id)
    o = db.get(Organization, s.org_id)
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "role": m.role,
        "organization": {"id": o.id, "name": o.name},
        "csrf": s.csrf,
        "branding": json.loads(o.branding),
    }


@router.post("/api/auth/logout", tags=["Authentication"])
def logout(response: Response, auth=Depends(identity), db=Depends(database)):
    db.delete(db.get(Session, auth[0].digest))
    db.commit()
    response.delete_cookie("uag_session", path="/")
    return {"ok": True}


@router.post("/api/auth/reset", tags=["Authentication"])
def reset_finish(data: ResetComplete, db=Depends(database)):
    r = db.get(Reset, digest(data.token))
    if not r or r.expires < now():
        raise Problem(400, "invalid_reset", "Reset token invalid or expired.")
    u = db.get(User, r.user_id)
    u.password = hasher.hash(data.password)
    db.query(Session).filter(Session.user_id == u.id).delete()
    db.query(Reset).filter(Reset.user_id == u.id).delete()
    db.commit()
    return {"ok": True}
