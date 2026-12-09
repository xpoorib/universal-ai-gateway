import hashlib
import secrets
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from cryptography.fernet import Fernet
from fastapi import Depends, Request
from .config import settings
from .db import database, Session, Member, now

hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def token():
    return secrets.token_urlsafe(32)


def encrypt(value):
    return (
        Fernet(settings().encryption_key.encode()).encrypt(value.encode()).decode()
        if value
        else ""
    )


def decrypt(value):
    return (
        Fernet(settings().encryption_key.encode()).decrypt(value.encode()).decode()
        if value
        else ""
    )


def verify(password, hashed):
    try:
        return hasher.verify(hashed, password)
    except VerificationError:
        return False


class Problem(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def identity(request: Request, db=Depends(database)):
    session = db.get(Session, digest(request.cookies.get("uag_session", "")))
    if not session or session.expires < now():
        raise Problem(401, "unauthenticated", "Sign in to continue.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        csrf = request.headers.get("x-csrf-token", "")
        if not secrets.compare_digest(csrf, session.csrf):
            raise Problem(403, "csrf_failed", "Invalid CSRF token.")
    member = db.get(Member, (session.org_id, session.user_id))
    if not member:
        raise Problem(403, "forbidden", "Organization membership required.")
    return session, member


def roles(*allowed):
    def check(auth=Depends(identity)):
        if auth[1].role not in allowed:
            raise Problem(403, "forbidden", "Your role cannot perform this action.")
        return auth

    return check


admin = roles("owner", "administrator")
writer = roles("owner", "administrator", "developer")
