"""OllamaClient tests. None of these touch a live Ollama server - each
uses an httpx.MockTransport with a canned handler function, per the
project rule that AI-layer tests must not depend on a live model.
"""
import json

import httpx
import pytest

from app.agents.clients.ollama_client import OllamaClient
from app.agents.exceptions import (
    OllamaInvalidResponseError,
    OllamaModelNotFoundError,
    OllamaTimeoutError,
    OllamaUnavailableError,
)


def make_client(handler) -> OllamaClient:
    transport = httpx.MockTransport(handler)
    return OllamaClient(
        base_url="http://fake-ollama:11434",
        model="test-model",
        timeout=5.0,
        transport=transport,
    )


async def test_generate_structured_returns_parsed_json():
    payload = {"job_title": "Backend Engineer", "required_skills": ["Python"]}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        body = json.loads(request.content)
        assert body["model"] == "test-model"
        assert body["format"] == {"type": "object"}
        return httpx.Response(200, json={"response": json.dumps(payload)})

    client = make_client(handler)
    result = await client.generate_structured(prompt="analyze this", schema={"type": "object"})
    assert result == payload


async def test_generate_structured_raises_on_malformed_json():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"response": "not valid json {{{"})

    client = make_client(handler)
    with pytest.raises(OllamaInvalidResponseError):
        await client.generate_structured(prompt="x", schema={"type": "object"})


async def test_generate_structured_raises_on_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out", request=request)

    client = make_client(handler)
    with pytest.raises(OllamaTimeoutError):
        await client.generate_structured(prompt="x", schema={"type": "object"})


async def test_generate_structured_raises_on_connection_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = make_client(handler)
    with pytest.raises(OllamaUnavailableError):
        await client.generate_structured(prompt="x", schema={"type": "object"})


async def test_generate_structured_raises_on_missing_model():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model not found"})

    client = make_client(handler)
    with pytest.raises(OllamaModelNotFoundError):
        await client.generate_structured(prompt="x", schema={"type": "object"})


async def test_is_available_true_when_server_responds():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"version": "0.1.0"})

    client = make_client(handler)
    assert await client.is_available() is True


async def test_is_available_false_when_unreachable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = make_client(handler)
    assert await client.is_available() is False


async def test_list_models_parses_tags_response():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(
            200, json={"models": [{"name": "qwen2.5:7b"}, {"name": "qwen3:8b"}]}
        )

    client = make_client(handler)
    models = await client.list_models()
    assert models == ["qwen2.5:7b", "qwen3:8b"]


async def test_has_model_true_when_present():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "test-model"}]})

    client = make_client(handler)
    assert await client.has_model() is True


async def test_has_model_false_when_absent():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "some-other-model"}]})

    client = make_client(handler)
    assert await client.has_model() is False
