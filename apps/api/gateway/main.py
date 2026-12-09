import json
import logging
import uuid
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from .config import settings
from .security import Problem

log = logging.getLogger("gateway")
log.setLevel(logging.INFO)
if not log.handlers:
    log.addHandler(logging.StreamHandler())
log.propagate = False
app = FastAPI(
    title="Universal AI Gateway",
    docs_url=None,
    redoc_url=None,
    version="0.1.0",
    description="Tenant-isolated AI gateway. Dashboard uses session cookies + CSRF. /v1 uses Bearer API keys. Models are provider-id/model-id.",
)


class LimitsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        # Buffer bounded input before executing handlers, including chunked bodies.
        chunks = []
        size = 0
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            size += len(msg.get("body", b""))
            if size > settings().request_body_limit:
                return await JSONResponse(
                    {
                        "error": {
                            "code": "body_too_large",
                            "message": "Request body exceeds limit.",
                        }
                    },
                    413,
                )(scope, receive, send)
            chunks.append(msg)
            if not msg.get("more_body"):
                break

        async def replay():
            if chunks:
                return chunks.pop(0)
            return await receive()

        await self.app(scope, replay, send)


app.add_middleware(LimitsMiddleware)


@app.middleware("http")
async def headers(request, call_next):
    request.state.request_id = str(uuid.uuid4())
    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and origin
        and origin != settings().app_url
    ):
        return JSONResponse(
            {"error": {"code": "origin_forbidden", "message": "Origin not allowed."}},
            403,
        )
    response = await call_next(request)
    response.headers.update(
        {
            "X-Request-ID": request.state.request_id,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "SAMEORIGIN",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'self'",
        }
    )
    if settings().secure_cookies:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.exception_handler(Problem)
async def problem(request, exc):
    return JSONResponse(
        {
            "error": {
                "message": exc.message,
                "type": "gateway_error",
                "code": exc.code,
                "request_id": getattr(request.state, "request_id", ""),
            }
        },
        exc.status,
    )


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {
            "error": {
                "code": "validation_error",
                "message": "Invalid request fields.",
                "fields": [".".join(map(str, x["loc"])) for x in exc.errors()],
            }
        },
        422,
    )


@app.exception_handler(Exception)
async def unexpected(request, exc):
    log.error(
        json.dumps(
            {
                "event": "internal_error",
                "request_id": getattr(request.state, "request_id", ""),
                "exception_type": type(exc).__name__,
            }
        )
    )
    return JSONResponse(
        {"error": {"code": "internal_error", "message": "An internal error occurred."}},
        500,
    )


from . import (
    routes_auth,
    routes_providers,
    routes_keys,
    routes_gateway,
    routes_administration,
    routes_analytics,
)

app.include_router(routes_auth.router)
app.include_router(routes_providers.router)
app.include_router(routes_keys.router)
app.include_router(routes_gateway.router)
app.include_router(routes_administration.router)
app.include_router(routes_analytics.router)

WEB = Path(__file__).resolve().parents[2] / "web"
app.mount("/assets", StaticFiles(directory=WEB), name="assets")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB / "index.html")


def openapi_contract():
    """Document the two intentionally separate authentication mechanisms."""
    if app.openapi_schema:
        return app.openapi_schema
    from fastapi.openapi.utils import get_openapi

    schema = get_openapi(
        title=app.title,
        version=app.version,
        routes=app.routes,
        description=app.description,
    )
    schema.setdefault("components", {})["securitySchemes"] = {
        "GatewayKey": {
            "type": "http",
            "scheme": "bearer",
            "description": "Scoped API key, shown only at creation or rotation.",
        },
        "DashboardSession": {
            "type": "apiKey",
            "in": "cookie",
            "name": "uag_session",
            "description": "24-hour HttpOnly session. Mutations also require X-CSRF-Token from /api/auth/me.",
        },
    }
    public = {"/v1/health", "/api/auth/login", "/api/auth/register", "/api/auth/reset"}
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            if not isinstance(operation, dict):
                continue
            if path not in public:
                operation["security"] = [
                    {
                        (
                            "GatewayKey"
                            if path.startswith("/v1/")
                            else "DashboardSession"
                        ): []
                    }
                ]
            if (
                path.startswith("/api/")
                and path not in public
                and method not in ("get", "head")
            ):
                operation.setdefault("parameters", []).append(
                    {
                        "name": "X-CSRF-Token",
                        "in": "header",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                )
    schema["paths"]["/v1/chat/completions"]["post"]["responses"]["200"]["content"][
        "text/event-stream"
    ] = {
        "schema": {"type": "string"},
        "description": "JSON data frames followed by data: [DONE]. Mid-stream errors are error objects.",
    }
    app.openapi_schema = schema
    return schema


app.openapi = openapi_contract
