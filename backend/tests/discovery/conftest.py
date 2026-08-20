"""Shared fixtures for the company-discovery test suite. Follows the same
pattern as tests/jobs/conftest.py / tests/browser/conftest.py: real local
HTML fixture servers (never a real company website), a real
BrowserManager/Chromium, and test doubles standing in for anything that
would otherwise require the network (a real search engine/API) or a real
company's DNS.

Two independent fixture servers are used (different ports = genuinely
different hosts, as far as Playwright/urlsplit are concerned):
- official_fixture_server_url: the "verified official company site",
  rendered from official_templates/*.html with __ATS_ORIGIN__ replaced
  by the real ats_fixture_server_url so a same-page link to "an external
  careers system" is a REAL cross-host navigation, not a same-host stand-in.
- ats_fixture_server_url: a generic external site, standing in both for
  "an unrecognized external careers system" and for "an unrelated
  company's website" (see test_domain_matcher.py / test_careers_discovery.py
  for why real Greenhouse/Lever/Workday/... domain-suffix RECOGNITION is
  covered by direct unit tests instead - it cannot be simulated with a
  127.0.0.1 test server, since that logic matches real domain suffixes).
"""
import functools
import http.server
import threading
from pathlib import Path

import pytest
import pytest_asyncio

from app.browser.browser_service import BrowserService, SessionStore
from app.browser.field_mapper import FieldMapper
from app.browser.form_detector import FormDetector
from app.browser.form_filler import FormFiller
from app.browser.manager import BrowserManager
from app.browser.page_inspector import PageInspector
from app.core.config import Settings
from app.discovery.company_discovery_service import CompanyDiscoveryService
from app.discovery.http_probe import HttpProbe

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _start_static_server(root: Path):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


@pytest.fixture(scope="module")
def ats_fixture_server_url():
    server, thread = _start_static_server(FIXTURES_DIR / "ats")
    port = server.server_address[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def official_fixture_server_url(tmp_path, ats_fixture_server_url):
    root = tmp_path / "official_site"
    root.mkdir()
    templates_dir = FIXTURES_DIR / "official_templates"
    for template_path in templates_dir.rglob("*.html"):
        relative = template_path.relative_to(templates_dir)
        content = template_path.read_text(encoding="utf-8").replace("__ATS_ORIGIN__", ats_fixture_server_url)
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    server, thread = _start_static_server(root)
    port = server.server_address[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def discovery_settings() -> Settings:
    return Settings(
        database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl",
        playwright_headless=True,
        playwright_timeout_ms=10_000,
        playwright_navigation_timeout_ms=10_000,
        company_discovery_max_domain_candidates=5,
        company_discovery_max_jobs=20,
        company_discovery_min_confidence=0.7,
        company_discovery_ambiguous_margin=0.15,
        company_discovery_navigation_delay_seconds=0.0,
    )


@pytest_asyncio.fixture
async def browser_manager(discovery_settings):
    manager = BrowserManager(discovery_settings)
    yield manager
    await manager.shutdown()


def make_browser_service(browser_manager: BrowserManager, settings: Settings) -> BrowserService:
    inspector = PageInspector()
    detector = FormDetector()
    filler = FormFiller()

    class _NoAnswerer:
        async def answer(self, *args, **kwargs):
            raise AssertionError("Discovery must never fill a form or call a contextual-answer provider")

    mapper = FieldMapper(_NoAnswerer())  # discovery never fills forms; never invoked
    return BrowserService(browser_manager, inspector, detector, mapper, filler, SessionStore(), settings)


def make_discovery_service(
    browser_service: BrowserService, search_provider, settings: Settings
) -> CompanyDiscoveryService:
    return CompanyDiscoveryService(browser_service, search_provider, settings, HttpProbe())
