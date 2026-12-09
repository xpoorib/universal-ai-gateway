import json
from fastapi.testclient import TestClient
from sqlalchemy import select
from gateway.main import app
from gateway.db import (
    DB,
    APIKey,
    RequestLog,
    User,
    Reset,
    now,
)
from gateway.security import digest, token
from conftest import register


def auth(k):
    return {"Authorization": "Bearer " + k["key"]}


def payload(p, stream=False):
    return {
        "model": p["id"] + "/mock-echo",
        "messages": [{"role": "user", "content": "Hello gateway"}],
        "stream": stream,
    }


def test_registration_login_logout(owner):
    assert owner.get("/api/auth/me").json()["role"] == "owner"
    assert owner.post("/api/auth/logout").status_code == 200
    assert owner.get("/api/auth/me").status_code == 401
    r = owner.post(
        "/api/auth/login",
        json={"email": "owner@example.com", "password": "a-secure-password-123"},
    )
    assert r.status_code == 200
    assert "httponly" in r.headers["set-cookie"].lower()
    with DB() as db:
        assert not db.scalar(select(User)).password.startswith("a-secure")


def test_invalid_login_and_validation(client):
    assert (
        client.post(
            "/api/auth/login", json={"email": "nobody@example.com", "password": "no"}
        ).status_code
        == 401
    )
    r = client.post("/api/auth/register", json={"email": "bad", "password": "secret"})
    assert r.status_code == 422
    assert "secret" not in r.text


def test_csrf_and_origin(owner):
    assert (
        owner.post(
            "/api/keys", json={"name": "bad"}, headers={"x-csrf-token": ""}
        ).status_code
        == 403
    )
    assert (
        owner.post(
            "/api/keys",
            json={"name": "bad"},
            headers={"origin": "https://evil.example"},
        ).status_code
        == 403
    )


def test_completion_models_usage(connected):
    c, p, k = connected
    r = c.get("/v1/models", headers=auth(k))
    assert r.status_code == 200
    assert r.json()["data"][0]["id"] == p["id"] + "/mock-echo"
    r = c.post("/v1/chat/completions", headers=auth(k), json=payload(p))
    assert r.status_code == 200, r.text
    assert (
        r.json()["choices"][0]["message"]["content"] == "Mock provider · Hello gateway"
    )
    assert "usage" not in r.json()
    assert r.headers["x-request-id"]
    u = c.get("/api/usage").json()
    assert u["total"] == 1
    assert u["reported_tokens"] is None
    assert c.get("/v1/usage", headers=auth(k)).json()["total"] == 1
    with DB() as db:
        stored = db.scalar(select(APIKey))
        assert stored.digest == digest(k["key"])
        assert stored.digest != k["key"]
        assert "Hello gateway" not in str(db.scalar(select(RequestLog)).__dict__)


def test_sse(connected):
    c, p, k = connected
    r = c.post("/v1/chat/completions", headers=auth(k), json=payload(p, True))
    assert r.status_code == 200
    assert "text/event-stream" in r.headers["content-type"]
    frames = [x[6:] for x in r.text.strip().split("\n\n")]
    assert frames[-1] == "[DONE]"
    chunks = [json.loads(x) for x in frames[:-1]]
    assert (
        "".join(x["choices"][0]["delta"].get("content", "") for x in chunks).strip()
        == "Mock provider · Hello gateway"
    )
    assert c.get("/api/usage").json()["requests"][0]["streaming"] is True


def test_rotation_revocation_and_budget(connected):
    c, p, k = connected
    assert c.get("/v1/models", headers=auth(k)).status_code == 200
    new = c.post("/api/keys/" + k["id"] + "/rotate").json()
    assert new["requests"] == 1
    assert c.get("/v1/models", headers=auth(k)).status_code == 401
    assert c.get("/v1/models", headers=auth(new)).status_code == 200
    assert c.delete("/api/keys/" + k["id"]).status_code == 200
    assert c.get("/v1/models", headers=auth(new)).status_code == 401
    assert "key" not in c.get("/api/keys").json()[0]


def test_quota_and_scope(connected):
    c, p, k = connected
    limited = c.post(
        "/api/keys",
        json={"name": "Limited", "rpm": 1, "request_limit": 2, "scopes": ["models"]},
    ).json()
    assert (
        c.post(
            "/v1/chat/completions", headers=auth(limited), json=payload(p)
        ).status_code
        == 403
    )
    assert c.get("/v1/models", headers=auth(limited)).status_code == 200
    assert c.get("/v1/models", headers=auth(limited)).status_code == 429


def test_tenant_isolation(connected):
    c, p, k = connected
    with TestClient(app) as other:
        register(other, "other@example.com")
        assert other.get("/api/providers").json() == []
        assert other.post("/api/providers/" + p["id"] + "/validate").status_code == 404
        assert other.delete("/api/keys/" + k["id"]).status_code == 404
        assert (
            other.post(
                "/api/keys", json={"name": "bad", "provider_id": p["id"]}
            ).status_code
            == 404
        )
        otherkey = other.post("/api/keys", json={"name": "other"}).json()
        assert (
            other.post(
                "/v1/chat/completions", headers=auth(otherkey), json=payload(p)
            ).status_code
            == 404
        )


def test_viewer_rbac_and_membership_revocation(connected):
    c, p, k = connected
    org = c.get("/api/auth/me").json()["organization"]["id"]
    with TestClient(app) as other:
        register(other, "viewer@example.com")
        uid = other.get("/api/auth/me").json()["id"]
        assert (
            c.post(
                "/api/members", json={"email": "viewer@example.com", "role": "viewer"}
            ).status_code
            == 200
        )
        assert other.post("/api/organizations/" + org + "/switch").status_code == 200
        assert other.get("/api/providers").status_code == 200
        assert (
            other.post(
                "/api/providers", json={"name": "bad", "kind": "mock"}
            ).status_code
            == 403
        )
        assert other.post("/api/keys", json={"name": "bad"}).status_code == 403
        assert other.get("/api/audit").status_code == 403
        assert c.delete("/api/members/" + uid).status_code == 200
        assert other.get("/api/auth/me").status_code == 401


def test_disable_and_unsupported_options(connected):
    c, p, k = connected
    assert (
        c.post(
            "/v1/chat/completions",
            headers=auth(k),
            json={**payload(p), "temperature": 0.5},
        ).status_code
        == 400
    )
    assert (
        c.post("/api/providers", json={"name": "bad", "kind": "browser"}).status_code
        == 422
    )
    assert c.delete("/api/providers/" + p["id"]).status_code == 200
    assert (
        c.post("/v1/chat/completions", headers=auth(k), json=payload(p)).status_code
        == 409
    )


def test_failure_normalization(connected, monkeypatch):
    from gateway.adapters import MockAdapter

    async def fail(self, p):
        raise RuntimeError("SECRET PROVIDER DETAIL")

    monkeypatch.setattr(MockAdapter, "complete", fail)
    c, p, k = connected
    r = c.post("/v1/chat/completions", headers=auth(k), json=payload(p))
    assert r.status_code == 502
    assert "SECRET" not in r.text
    assert c.get("/api/usage").json()["failed"] == 1


def test_failed_connection(owner, monkeypatch):
    from gateway.adapters import MockAdapter

    async def fail(self):
        raise RuntimeError("bad")

    monkeypatch.setattr(MockAdapter, "models", fail)
    p = owner.post("/api/providers", json={"name": "broken", "kind": "mock"}).json()
    assert owner.post("/api/providers/" + p["id"] + "/validate").status_code == 502
    assert owner.get("/api/providers").json()[0]["status"] == "error"


def test_midstream_error(connected, monkeypatch):
    from gateway.adapters import MockAdapter

    async def stream(self, p):
        yield {"choices": [{"delta": {"content": "first"}}]}
        raise RuntimeError("secret")

    monkeypatch.setattr(MockAdapter, "stream", stream)
    c, p, k = connected
    r = c.post("/v1/chat/completions", headers=auth(k), json=payload(p, True))
    assert r.status_code == 200
    assert "provider_unavailable" in r.text
    assert "secret" not in r.text
    assert c.get("/api/usage").json()["failed"] == 1


def test_password_reset_single_use(owner):
    with DB() as db:
        u = db.scalar(select(User))
        raw = token()
        db.add(Reset(digest=digest(raw), user_id=u.id, expires=now() + 60))
        db.commit()
    data = {"token": raw, "password": "new-password-secure-123"}
    assert owner.post("/api/auth/reset", json=data).status_code == 200
    assert owner.post("/api/auth/reset", json=data).status_code == 400
    assert owner.get("/api/auth/me").status_code == 401
    assert (
        owner.post(
            "/api/auth/login",
            json={"email": "owner@example.com", "password": data["password"]},
        ).status_code
        == 200
    )


def test_request_body_limits(owner):
    r = owner.post(
        "/api/providers",
        content=b"x" * 262145,
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 413


def test_health_and_static(client):
    assert client.get("/v1/health").json()["status"] == "ok"
    assert client.get("/").status_code == 200
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_embeddings_honestly_unsupported(connected):
    c, p, k = connected
    r = c.post("/v1/embeddings", headers=auth(k), json={"input": "test"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "capability_unsupported"


def test_expired_key_and_provider_restriction(connected):
    c, p, k = connected
    another = c.post("/api/providers", json={"name": "Second", "kind": "mock"}).json()
    c.post("/api/providers/" + another["id"] + "/validate")
    scoped = c.post("/api/keys", json={"name": "Scoped", "provider_id": p["id"]}).json()
    assert (
        c.post(
            "/v1/chat/completions", headers=auth(scoped), json=payload(another)
        ).status_code
        == 403
    )
    with DB() as db:
        db.get(APIKey, scoped["id"]).expires = now() - 1
        db.commit()
    assert c.get("/v1/models", headers=auth(scoped)).status_code == 401


def test_atomic_concurrent_quota(connected):
    from concurrent.futures import ThreadPoolExecutor

    c, p, k = connected
    limited = c.post(
        "/api/keys", json={"name": "Single call", "request_limit": 1}
    ).json()
    with ThreadPoolExecutor(max_workers=5) as pool:
        codes = list(
            pool.map(
                lambda _: c.get("/v1/models", headers=auth(limited)).status_code,
                range(10),
            )
        )
    assert codes.count(200) == 1
    assert codes.count(429) == 9
