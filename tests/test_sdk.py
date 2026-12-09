import sys
from pathlib import Path
import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages/sdk-python"))
from uag_client import Gateway, GatewayError


def test_python_sdk_success_and_stream():
    def handler(req):
        assert req.headers["authorization"] == "Bearer secret"
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "mock/model"}]})
        return httpx.Response(
            200,
            text='data: {"choices":[{"delta":{"content":"hello"}}]}\n\ndata: [DONE]\n\n',
            headers={"content-type": "text/event-stream"},
        )

    with Gateway("https://gateway.example/v1", "secret") as g:
        g.client.close()
        g.client = httpx.Client(
            base_url="https://gateway.example/v1/",
            headers={"Authorization": "Bearer secret"},
            transport=httpx.MockTransport(handler),
        )
        assert g.models()["data"][0]["id"] == "mock/model"
        assert (
            list(g.stream("mock/model", [{"role": "user", "content": "hi"}]))[0][
                "choices"
            ][0]["delta"]["content"]
            == "hello"
        )


def test_python_sdk_error():
    with Gateway("https://gateway.example/v1", "secret") as g:
        g.client.close()
        g.client = httpx.Client(
            base_url="https://gateway.example/v1/",
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    401,
                    json={
                        "error": {"code": "invalid_api_key", "message": "Invalid key"}
                    },
                )
            ),
        )
        with pytest.raises(GatewayError) as error:
            g.models()
        assert error.value.code == "invalid_api_key"
