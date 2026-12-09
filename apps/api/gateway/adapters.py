"""Explicit capability registry. No discovery or automation of arbitrary websites."""

import asyncio
import ipaddress
import json
import socket
import time
from dataclasses import dataclass
from typing import Protocol, AsyncIterator
from urllib.parse import urlsplit
import httpx
from .config import settings
from .security import Problem, decrypt


@dataclass(frozen=True)
class Capabilities:
    streaming: bool = True
    embeddings: bool = False
    temperature: bool = True
    max_tokens: bool = True


class Adapter(Protocol):
    capabilities: Capabilities

    async def models(self) -> list[str]: ...
    async def complete(self, payload: dict) -> dict: ...
    def stream(self, payload: dict) -> AsyncIterator[dict]: ...


async def safe_url(base):
    try:
        u = urlsplit(base)
        port = u.port
    except ValueError:
        raise Problem(400, "unsafe_url", "Malformed provider URL.")
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.query
        or u.fragment
        or port not in (None, 443)
    ):
        raise Problem(
            400,
            "unsafe_url",
            "Use an HTTPS URL on port 443 without credentials, query, or fragment.",
        )
    allowed = {
        h.strip().lower() for h in settings().provider_hosts.split(",") if h.strip()
    }
    if u.hostname.lower() not in allowed:
        raise Problem(
            400,
            "host_not_allowed",
            "Provider hostname must be allowlisted by the operator.",
        )
    try:
        addresses = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(
                u.hostname, 443, type=socket.SOCK_STREAM
            ),
            timeout=10,
        )
    except (OSError, TimeoutError):
        raise Problem(502, "dns_failed", "Provider DNS lookup failed.")
    ips = list(dict.fromkeys(a[4][0] for a in addresses))
    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
        raise Problem(
            400, "unsafe_url", "Private, reserved, and metadata networks are forbidden."
        )
    return u.hostname, ips[0]


class MockAdapter:
    capabilities = Capabilities(temperature=False, max_tokens=False)

    async def models(self):
        return ["mock-echo"]

    async def complete(self, p):
        text = next(
            (m["content"] for m in reversed(p["messages"]) if m["role"] == "user"), ""
        )
        return {
            "id": "chatcmpl-mock",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": "mock-echo",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": "Mock provider · " + text,
                    },
                    "finish_reason": "stop",
                }
            ],
        }

    async def stream(self, p):
        result = await self.complete(p)
        for text in result["choices"][0]["message"]["content"].split(" "):
            await asyncio.sleep(0.025)
            yield {
                "id": result["id"],
                "object": "chat.completion.chunk",
                "created": result["created"],
                "model": "mock-echo",
                "choices": [
                    {
                        "index": 0,
                        "delta": {"content": text + " "},
                        "finish_reason": None,
                    }
                ],
            }
        yield {
            "id": result["id"],
            "object": "chat.completion.chunk",
            "created": result["created"],
            "model": "mock-echo",
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        }


class OpenAIAdapter:
    capabilities = Capabilities()

    def __init__(self, provider):
        self.base = provider.base_url.rstrip("/")
        self.secret = decrypt(provider.credential)

    async def request(self, path, payload=None):
        host, ip = await safe_url(self.base)
        url = httpx.URL(self.base + path).copy_with(host=ip)
        client = httpx.AsyncClient(
            timeout=httpx.Timeout(60, connect=10),
            follow_redirects=False,
            trust_env=False,
        )
        req = client.build_request(
            "GET" if payload is None else "POST",
            url,
            headers={"Host": host, "Authorization": "Bearer " + self.secret},
            json=payload,
            extensions={"sni_hostname": host},
        )
        try:
            response = await client.send(req, stream=True)
            if response.status_code != 200:
                code = (
                    "provider_auth_failed"
                    if response.status_code in (401, 403)
                    else (
                        "provider_rate_limited"
                        if response.status_code == 429
                        else "provider_error"
                    )
                )
                raise Problem(
                    429 if response.status_code == 429 else 502,
                    code,
                    "Provider rejected the request. Check configuration and provider limits.",
                )
            return client, response
        except BaseException:
            await client.aclose()
            raise

    async def json(self, path, payload=None):
        client, response = await self.request(path, payload)
        try:
            data = bytearray()
            async with asyncio.timeout(120):
                async for chunk in response.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > 4_194_304:
                        raise Problem(
                            502,
                            "provider_response_too_large",
                            "Provider response exceeded the size limit.",
                        )
            return json.loads(data)
        finally:
            await response.aclose()
            await client.aclose()

    async def models(self):
        data = await self.json("/models")
        return [m["id"] for m in data["data"] if isinstance(m.get("id"), str)][:1000]

    async def complete(self, p):
        data = await self.json("/chat/completions", p)
        if not isinstance(data.get("choices"), list):
            raise Problem(
                502,
                "invalid_provider_response",
                "Provider returned an invalid completion.",
            )
        return data

    async def stream(self, p):
        client, response = await self.request("/chat/completions", p)
        try:
            if "text/event-stream" not in response.headers.get("content-type", ""):
                raise Problem(
                    502, "invalid_provider_response", "Expected an SSE response."
                )
            # Bound total bytes as well as the duration to contain malformed SSE streams.
            buffer = ""
            total = 0
            async with asyncio.timeout(300):
                async for chunk in response.aiter_text():
                    total += len(chunk.encode("utf-8"))
                    if total > 4_194_304:
                        raise Problem(
                            502,
                            "provider_response_too_large",
                            "Stream exceeded size limit.",
                        )
                    buffer += chunk
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        if line.startswith("data:"):
                            value = line[5:].strip()
                            if value == "[DONE]":
                                return
                            if value:
                                event = json.loads(value)
                                if (
                                    not isinstance(event, dict)
                                    or "error" in event
                                    or not isinstance(event.get("choices"), list)
                                ):
                                    raise Problem(
                                        502,
                                        "invalid_provider_response",
                                        "Provider returned an invalid or failed stream event.",
                                    )
                                yield event
            raise Problem(
                502,
                "stream_interrupted",
                "Provider stream ended without a completion marker.",
            )
        finally:
            await response.aclose()
            await client.aclose()


REGISTRY = {
    "mock": MockAdapter,
    "openai": OpenAIAdapter,
    "openai-compatible": OpenAIAdapter,
}


def adapter(provider):
    cls = REGISTRY.get(provider.kind)
    if not cls:
        raise Problem(
            400,
            "unsupported_provider",
            "No authorized adapter is installed for this provider.",
        )
    return cls() if provider.kind == "mock" else cls(provider)


def normalize(exc):
    if isinstance(exc, Problem):
        return exc
    if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        return Problem(504, "provider_timeout", "Provider timed out.")
    return Problem(
        502,
        "provider_unavailable",
        "Provider unavailable or returned an invalid response.",
    )
