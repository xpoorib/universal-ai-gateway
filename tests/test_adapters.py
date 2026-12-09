import socket
from unittest.mock import AsyncMock
import httpx
import pytest
from gateway.adapters import safe_url, OpenAIAdapter, normalize
from gateway.security import Problem, encrypt, decrypt
from gateway.db import Provider


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "http://api.openai.com/v1",
        "https://localhost/v1",
        "https://api.openai.com:444/v1",
        "https://user:pass@api.openai.com/v1",
        "https://api.openai.com/v1?q=x",
        "https://169.254.169.254/latest",
        "https://evil.example/v1",
    ],
)
async def test_url_rejected(url):
    with pytest.raises(Problem):
        await safe_url(url)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.1",
        "169.254.169.254",
        "::1",
        "::ffff:127.0.0.1",
        "100.64.0.1",
        "192.168.1.1",
    ],
)
async def test_private_dns_rejected(ip, monkeypatch):
    import asyncio

    monkeypatch.setattr(
        asyncio.get_running_loop(),
        "getaddrinfo",
        AsyncMock(
            return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))]
        ),
    )
    with pytest.raises(Problem):
        await safe_url("https://api.openai.com/v1")


@pytest.mark.asyncio
async def test_pinned_ip_tls_and_official_adapter(monkeypatch):
    import gateway.adapters as adapters

    monkeypatch.setattr(
        adapters, "safe_url", AsyncMock(return_value=("api.openai.com", "8.8.8.8"))
    )
    actual = httpx.AsyncClient
    seen = []

    def handler(req):
        seen.append(req)
        assert req.url.host == "8.8.8.8"
        assert req.headers["host"] == "api.openai.com"
        assert req.extensions["sni_hostname"] == "api.openai.com"
        assert req.headers["authorization"] == "Bearer test-secret"
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "gpt-test"}]})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "response"}}],
                "usage": {"total_tokens": 3},
            },
        )

    monkeypatch.setattr(
        adapters.httpx,
        "AsyncClient",
        lambda **kwargs: actual(transport=httpx.MockTransport(handler), **kwargs),
    )
    p = Provider(
        kind="openai",
        base_url="https://api.openai.com/v1",
        credential=encrypt("test-secret"),
    )
    a = OpenAIAdapter(p)
    assert await a.models() == ["gpt-test"]
    assert (await a.complete({"model": "gpt-test", "messages": []}))["usage"][
        "total_tokens"
    ] == 3
    assert len(seen) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status,code",
    [
        (401, "provider_auth_failed"),
        (403, "provider_auth_failed"),
        (429, "provider_rate_limited"),
        (302, "provider_error"),
        (500, "provider_error"),
    ],
)
async def test_upstream_errors(status, code, monkeypatch):
    import gateway.adapters as adapters

    monkeypatch.setattr(
        adapters, "safe_url", AsyncMock(return_value=("api.openai.com", "8.8.8.8"))
    )
    actual = httpx.AsyncClient
    monkeypatch.setattr(
        adapters.httpx,
        "AsyncClient",
        lambda **kwargs: actual(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(status, text="secret")
            ),
            **kwargs
        ),
    )
    with pytest.raises(Problem) as err:
        await OpenAIAdapter(
            Provider(base_url="https://api.openai.com/v1", credential=encrypt("test"))
        ).models()
    assert err.value.code == code
    assert "secret" not in err.value.message


def test_credential_encryption():
    secret = encrypt("private-token")
    assert "private-token" not in secret
    assert decrypt(secret) == "private-token"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "https://api.openai.com:bad/v1",
        "https://[invalid/v1",
        "https://api.openai.com:99999/v1",
    ],
)
async def test_malformed_url_returns_client_error(url):
    with pytest.raises(Problem) as error:
        await safe_url(url)
    assert error.value.status == 400


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "body,success",
    [
        ('data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n', True),
        ('data: {"choices":[]}\n\n', False),
        ('data: {"error":{"message":"provider secret"}}\n\n', False),
        ("data: not-json\n\n", False),
    ],
)
async def test_official_stream_contract(body, success, monkeypatch):
    import gateway.adapters as adapters

    monkeypatch.setattr(
        adapters, "safe_url", AsyncMock(return_value=("api.openai.com", "8.8.8.8"))
    )
    actual = httpx.AsyncClient
    monkeypatch.setattr(
        adapters.httpx,
        "AsyncClient",
        lambda **kwargs: actual(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200, text=body, headers={"content-type": "text/event-stream"}
                )
            ),
            **kwargs
        ),
    )
    a = OpenAIAdapter(
        Provider(base_url="https://api.openai.com/v1", credential=encrypt("test"))
    )
    if success:
        assert [x async for x in a.stream({})][0]["choices"][0]["delta"][
            "content"
        ] == "ok"
    else:
        with pytest.raises(Exception) as error:
            [x async for x in a.stream({})]
        assert "provider secret" not in normalize(error.value).message
