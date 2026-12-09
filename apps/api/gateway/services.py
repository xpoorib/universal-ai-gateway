import json
import logging
import time
from dataclasses import asdict
from datetime import datetime, timezone
from fastapi import Depends, Request
from sqlalchemy import select, update, case
from sqlalchemy.exc import IntegrityError
from .config import settings
from .db import (
    DB,
    database,
    Member,
    Session,
    Provider,
    APIKey,
    RequestLog,
    Throttle,
    now,
    audit,
)
from .security import Problem, digest, token
from .adapters import adapter

log = logging.getLogger("gateway")


def throttle(db, name, limit=15):
    # Each time bucket is a database row, shared by all workers.
    bucket = int(now() // 60)
    key = digest(name) + ":" + str(bucket)
    try:
        with db.begin_nested():
            db.add(Throttle(id=key, count=0, expires=now() + 120))
            db.flush()
    except IntegrityError:
        pass
    result = db.execute(
        update(Throttle)
        .where(Throttle.id == key, Throttle.count < limit)
        .values(count=Throttle.count + 1)
    )
    db.commit()
    if not result.rowcount:
        raise Problem(429, "rate_limited", "Too many attempts. Try again later.")


def create_session(db, user, org, response):
    raw = token()
    csrf = token()
    db.add(
        Session(
            digest=digest(raw),
            user_id=user.id,
            org_id=org,
            csrf=csrf,
            expires=now() + 86400,
        )
    )
    db.commit()
    response.set_cookie(
        "uag_session",
        raw,
        httponly=True,
        secure=settings().secure_cookies,
        samesite="strict",
        max_age=86400,
        path="/",
    )
    return {"csrf": csrf}


def owned(db, cls, id, org):
    value = db.get(cls, id)
    if not value or value.org_id != org:
        raise Problem(404, "not_found", "Resource not found.")
    return value


def provider_view(p):
    return {
        "id": p.id,
        "name": p.name,
        "kind": p.kind,
        "base_url": p.base_url,
        "status": p.status,
        "models": json.loads(p.models),
        "capabilities": asdict(adapter(p).capabilities),
        "last_checked": p.last_checked,
        "created": p.created,
    }


def key_view(k):
    return {
        field: getattr(k, field)
        for field in (
            "id",
            "name",
            "prefix",
            "provider_id",
            "scopes",
            "rpm",
            "request_limit",
            "requests",
            "revoked",
            "expires",
            "last_used",
            "created",
            "user_id",
        )
    }


def new_key(db, data, auth):
    if data.provider_id:
        owned(db, Provider, data.provider_id, auth[0].org_id)
    raw = "uag_" + token()
    k = APIKey(
        org_id=auth[0].org_id,
        user_id=auth[0].user_id,
        name=data.name,
        digest=digest(raw),
        prefix=raw[:12],
        provider_id=data.provider_id,
        scopes=",".join(data.scopes),
        rpm=data.rpm,
        request_limit=data.request_limit,
        expires=now() + data.expires_days * 86400,
    )
    db.add(k)
    db.flush()
    audit(db, k.org_id, k.user_id, "key.created", k.id)
    return k, raw


def editable_key(db, id, auth):
    k = owned(db, APIKey, id, auth[0].org_id)
    if auth[1].role not in ("owner", "administrator") and k.user_id != auth[0].user_id:
        raise Problem(403, "forbidden", "Key ownership required.")
    return k


def api_auth(request: Request, db=Depends(database)):
    raw = request.headers.get("authorization", "")
    k = db.scalar(
        select(APIKey).where(
            APIKey.digest == digest(raw[7:] if raw.startswith("Bearer ") else "")
        )
    )
    if not k or k.revoked or (k.expires and k.expires < now()):
        raise Problem(401, "invalid_api_key", "API key invalid or expired.")
    member = db.get(Member, (k.org_id, k.user_id))
    if not member or member.role == "viewer":
        raise Problem(403, "forbidden", "Key owner no longer has API access.")
    scope = (
        "chat"
        if request.url.path.endswith(("completions", "embeddings"))
        else request.url.path.rsplit("/", 1)[-1]
    )
    if scope not in k.scopes.split(","):
        raise Problem(403, "insufficient_scope", "API key lacks the required scope.")
    window = int(now() // 60)
    result = db.execute(
        update(APIKey)
        .where(
            APIKey.id == k.id,
            APIKey.revoked == False,
            APIKey.requests < APIKey.request_limit,
            ((APIKey.window != window) | (APIKey.window_count < APIKey.rpm)),
        )
        .values(
            requests=APIKey.requests + 1,
            last_used=now(),
            window=window,
            window_count=case(
                (APIKey.window == window, APIKey.window_count + 1), else_=1
            ),
        )
    )
    db.commit()
    if not result.rowcount:
        raise Problem(429, "quota_exceeded", "Request quota or rate limit exceeded.")
    return k


def accessible_providers(db, k):
    q = select(Provider).where(
        Provider.org_id == k.org_id, Provider.status == "connected"
    )
    if k.provider_id:
        q = q.where(Provider.id == k.provider_id)
    return list(db.scalars(q))


def record(k, p, data, rid, started, status, usage):
    with DB() as db:
        db.add(
            RequestLog(
                id=rid,
                org_id=k.org_id,
                key_id=k.id,
                provider_id=p.id,
                model=data.model,
                status=status,
                latency_ms=int((time.monotonic() - started) * 1000),
                streaming=data.stream,
                usage=json.dumps(usage) if usage else None,
            )
        )
        db.commit()
    log.info(json.dumps({"event": "completion", "request_id": rid, "status": status}))


def usage_report(db, org, days=30, key_id=None, provider_id=None):
    q = select(RequestLog).where(
        RequestLog.org_id == org, RequestLog.created >= now() - days * 86400
    )
    if key_id:
        q = q.where(RequestLog.key_id == key_id)
    if provider_id:
        q = q.where(RequestLog.provider_id == provider_id)
    # Bounded query. Aggregations cover the latest 10k matching requests.
    rows = list(db.scalars(q.order_by(RequestLog.created.desc()).limit(10000)))
    daily = {}
    by_provider = {}
    known_tokens = 0
    reported = 0
    for r in rows:
        day = datetime.fromtimestamp(r.created, timezone.utc).strftime("%Y-%m-%d")
        daily[day] = daily.get(day, 0) + 1
        by_provider[r.provider_id] = by_provider.get(r.provider_id, 0) + 1
        u = json.loads(r.usage) if r.usage else {}
        if isinstance(u.get("total_tokens"), int):
            known_tokens += u["total_tokens"]
            reported += 1
    return {
        "total": len(rows),
        "successful": sum(r.status == 200 for r in rows),
        "failed": sum(r.status != 200 for r in rows),
        "average_latency_ms": (
            round(sum(r.latency_ms for r in rows) / len(rows)) if rows else 0
        ),
        "reported_tokens": known_tokens if reported else None,
        "usage_reporting_requests": reported,
        "daily": daily,
        "by_provider": by_provider,
        "truncated": len(rows) == 10000,
        "requests": [
            {
                f: getattr(r, f)
                for f in (
                    "id",
                    "provider_id",
                    "key_id",
                    "model",
                    "status",
                    "latency_ms",
                    "streaming",
                    "created",
                )
            }
            for r in rows[:100]
        ],
    }
