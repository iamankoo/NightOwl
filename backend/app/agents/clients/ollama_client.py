"""Thin async HTTP client for a local Ollama server.

This is the only module in the codebase that speaks HTTP to Ollama. It
knows nothing about job descriptions or resumes - it just sends prompts
and (optionally) a JSON schema to constrain the model's output to, and
returns parsed JSON. Callers (JobAnalyzer, ResumeMatcher) are responsible
for building prompts and validating the returned dict against a Pydantic
schema.

Every method takes an httpx.AsyncClient built in __init__, which accepts
an optional `transport` - tests inject an httpx.MockTransport there so the
whole AI layer can be exercised without a live Ollama server.
"""
import json
from typing import Any

import httpx

from app.agents.exceptions import (
    OllamaInvalidResponseError,
    OllamaModelNotFoundError,
    OllamaTimeoutError,
    OllamaUnavailableError,
)


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._http = httpx.AsyncClient(
            base_url=self.base_url, timeout=timeout, transport=transport
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def is_available(self) -> bool:
        """Whether the Ollama server itself is reachable (says nothing
        about whether the configured model is present - see has_model)."""
        try:
            response = await self._http.get("/api/version", timeout=5.0)
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def list_models(self) -> list[str]:
        try:
            response = await self._http.get("/api/tags", timeout=5.0)
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError("Timed out listing Ollama models") from exc
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Could not reach Ollama at {self.base_url}: {exc}"
            ) from exc

        data = response.json()
        return [entry["name"] for entry in data.get("models", [])]

    async def has_model(self, model: str | None = None) -> bool:
        target = model or self.model
        available = await self.list_models()
        return target in available

    async def generate_structured(
        self, prompt: str, schema: dict[str, Any], system: str | None = None
    ) -> dict[str, Any]:
        """Ask Ollama to generate output constrained to `schema` (a JSON
        Schema, typically Model.model_json_schema()), and return the
        parsed JSON dict. Raises on connection failure, timeout, missing
        model, or output that isn't valid JSON - never returns fabricated
        data on failure.
        """
        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "format": schema,
            "stream": False,
        }
        if system:
            payload["system"] = system

        try:
            response = await self._http.post("/api/generate", json=payload)
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError(
                f"Ollama request timed out after {self.timeout}s"
            ) from exc
        except httpx.ConnectError as exc:
            raise OllamaUnavailableError(
                f"Could not connect to Ollama at {self.base_url}: {exc}"
            ) from exc

        if response.status_code == 404:
            raise OllamaModelNotFoundError(
                f"Model '{self.model}' is not available on this Ollama server. "
                f"Pull it first with: ollama pull {self.model}"
            )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise OllamaUnavailableError(f"Ollama returned an error: {exc}") from exc

        body = response.json()
        raw_text = body.get("response", "")
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise OllamaInvalidResponseError(
                f"Ollama did not return valid JSON: {exc}. Raw output: {raw_text[:500]!r}"
            ) from exc
