"""Minimal synchronous client with bounded transport timeouts and SSE support."""

import json
import httpx


class GatewayError(Exception):
    def __init__(self, error):
        self.code = error.get("code", "gateway_error")
        self.request_id = error.get("request_id")
        super().__init__(error.get("message", "Gateway request failed"))


class Gateway:
    def __init__(self, base_url: str, api_key: str):
        self.client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"Authorization": "Bearer " + api_key},
            timeout=90,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.client.close()

    @staticmethod
    def check(response):
        if response.is_error:
            response.read()
            try:
                error = response.json().get("error", {})
            except ValueError:
                error = {"message": "Invalid error response"}
            raise GatewayError(error)

    def models(self):
        r = self.client.get("models")
        self.check(r)
        return r.json()

    def complete(self, model, messages, **options):
        r = self.client.post(
            "chat/completions",
            json={**options, "model": model, "messages": messages, "stream": False},
        )
        self.check(r)
        return r.json()

    def stream(self, model, messages, **options):
        with self.client.stream(
            "POST",
            "chat/completions",
            json={**options, "model": model, "messages": messages, "stream": True},
        ) as r:
            self.check(r)
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                value = line[5:].strip()
                if value == "[DONE]":
                    return
                if not value:
                    continue
                event = json.loads(value)
                if "error" in event:
                    raise GatewayError(event["error"])
                yield event
            raise GatewayError(
                {
                    "code": "stream_interrupted",
                    "message": "Stream ended without a completion marker",
                }
            )
