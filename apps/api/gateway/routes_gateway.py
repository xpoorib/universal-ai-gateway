import asyncio
import json
import logging
import time
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from .version import VERSION
from .db import database, Provider
from .security import Problem
from .schemas import Chat
from .adapters import adapter, normalize

log = logging.getLogger("gateway")
from .services import (
    owned,
    provider_view,
    api_auth,
    accessible_providers,
    record,
    usage_report,
)

router = APIRouter()


@router.get("/v1/models", tags=["Gateway"])
def models(k=Depends(api_auth), db=Depends(database)):
    return {
        "object": "list",
        "data": [
            {
                "id": p.id + "/" + m,
                "object": "model",
                "created": int(p.created),
                "owned_by": p.name,
            }
            for p in accessible_providers(db, k)
            for m in json.loads(p.models)
        ],
    }


@router.get("/v1/providers", tags=["Gateway"])
def gateway_providers(k=Depends(api_auth), db=Depends(database)):
    return {"data": [provider_view(p) for p in accessible_providers(db, k)]}


@router.get("/v1/health", tags=["Gateway"])
def health(db=Depends(database)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "version": VERSION}


@router.post("/v1/embeddings", tags=["Gateway"])
def embeddings(k=Depends(api_auth)):
    raise Problem(
        400,
        "capability_unsupported",
        "No installed adapter advertises embedding support.",
    )


@router.post("/v1/chat/completions", tags=["Gateway"])
async def chat(data: Chat, request: Request, k=Depends(api_auth), db=Depends(database)):
    pid, sep, model = data.model.partition("/")
    p = owned(db, Provider, pid, k.org_id)
    if k.provider_id and k.provider_id != p.id:
        raise Problem(
            403, "provider_forbidden", "Key is restricted to another provider."
        )
    if p.status != "connected":
        raise Problem(
            409, "provider_not_connected", "Validate the provider before use."
        )
    if not sep or model not in json.loads(p.models):
        raise Problem(
            400, "model_not_found", "Select an available provider/model identifier."
        )
    a = adapter(p)
    for option in ("temperature", "max_tokens"):
        if getattr(data, option) is not None and not getattr(a.capabilities, option):
            raise Problem(
                400,
                "capability_unsupported",
                option + " is not supported by this adapter.",
            )
    payload = data.model_dump(exclude_none=True)
    payload["model"] = model
    rid = request.state.request_id
    started = time.monotonic()
    if not data.stream:
        try:
            result = await a.complete(payload)
            result["model"] = data.model
            result["id"] = "chatcmpl-" + rid
            record(k, p, data, rid, started, 200, result.get("usage"))
            return result
        except Exception as exc:
            e = normalize(exc)
            record(k, p, data, rid, started, e.status, None)
            raise e
    # Prime upstream before sending HTTP 200, so authentication failures retain their status.
    source = a.stream(payload)
    try:
        first = await anext(source)
    except Exception as exc:
        e = normalize(exc)
        record(k, p, data, rid, started, e.status, None)
        raise e

    async def events():
        status = 200
        usage = None

        def frame(chunk):
            chunk["model"] = data.model
            chunk["id"] = "chatcmpl-" + rid
            return "data: " + json.dumps(chunk) + "\n\n"

        try:
            usage = first.get("usage")
            yield frame(first)
            async for chunk in source:
                usage = chunk.get("usage") or usage
                yield frame(chunk)
            yield "data: [DONE]\n\n"
        except asyncio.CancelledError:
            status = 499
            raise
        except Exception as exc:
            e = normalize(exc)
            status = e.status
            yield "data: " + json.dumps(
                {"error": {"code": e.code, "message": e.message, "request_id": rid}}
            ) + "\n\n"
            yield "data: [DONE]\n\n"
        finally:
            await source.aclose()
            record(k, p, data, rid, started, status, usage)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


@router.get("/v1/usage", tags=["Gateway"])
def api_usage(k=Depends(api_auth), db=Depends(database)):
    return usage_report(db, k.org_id, key_id=k.id)
