"""HttpProbe tests via an injected httpx.MockTransport - no real network
call, following the project's standard transport-injection pattern (see
app/agents/clients/ollama_client.py)."""
import httpx

from app.discovery.http_probe import HttpProbe


def _transport(handler):
    return httpx.MockTransport(handler)


async def test_path_exists_true_for_2xx():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="ok")

    probe = HttpProbe(transport=_transport(handler))
    assert await probe.path_exists("https://acme.example/careers") is True


async def test_path_exists_false_for_404():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="not found")

    probe = HttpProbe(transport=_transport(handler))
    assert await probe.path_exists("https://acme.example/careers") is False


async def test_path_exists_false_on_connection_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    probe = HttpProbe(transport=_transport(handler))
    assert await probe.path_exists("https://acme.example/careers") is False


async def test_robots_disallow_parsed_for_wildcard_agent():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text="User-agent: *\nDisallow: /private\nDisallow: /admin\n\nUser-agent: Googlebot\nDisallow: /careers\n",
        )

    probe = HttpProbe(transport=_transport(handler))
    disallowed = await probe.fetch_robots_disallowed_paths("https://acme.example")
    assert disallowed == {"/private", "/admin"}


async def test_robots_missing_returns_empty_set():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    probe = HttpProbe(transport=_transport(handler))
    assert await probe.fetch_robots_disallowed_paths("https://acme.example") == set()
