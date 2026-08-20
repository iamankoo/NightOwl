"""Lightweight, non-Playwright HTTP existence/robots.txt checks - used
only to cheaply rule deterministic careers-path fallbacks (e.g. "/jobs")
in or out before spending a full browser navigation on each one, and to
respect robots.txt (politeness - see the Phase 6B spec's rate-limiting
requirement). Never used for anything but these two read-only checks;
all real content extraction still goes through BrowserService/Playwright
(see company_discovery_service.py).

Follows the existing project pattern (app/agents/clients/ollama_client.py)
of an injectable httpx.AsyncClient/transport so tests never make a real
network call.
"""
import httpx


class HttpProbe:
    def __init__(self, transport: httpx.MockTransport | None = None, timeout: float = 5.0):
        self._http = httpx.AsyncClient(transport=transport, timeout=timeout, follow_redirects=True)

    async def path_exists(self, base_url: str) -> bool:
        try:
            response = await self._http.get(base_url)
        except httpx.HTTPError:
            return False
        return 200 <= response.status_code < 400

    async def fetch_robots_disallowed_paths(self, origin: str) -> set[str]:
        """A deliberately minimal robots.txt parser: collects every
        `Disallow:` path listed under a `User-agent: *` block. Good
        enough to skip an explicitly-disallowed deterministic fallback
        path - not a full robots.txt implementation."""
        try:
            response = await self._http.get(f"{origin}/robots.txt")
        except httpx.HTTPError:
            return set()
        if response.status_code != 200:
            return set()

        disallowed: set[str] = set()
        applies_to_all = False
        for line in response.text.splitlines():
            line = line.split("#", 1)[0].strip()
            if not line or ":" not in line:
                continue
            key, _, value = line.partition(":")
            key = key.strip().lower()
            value = value.strip()
            if key == "user-agent":
                applies_to_all = value == "*"
            elif key == "disallow" and applies_to_all and value:
                disallowed.add(value)
        return disallowed

    async def aclose(self) -> None:
        await self._http.aclose()
