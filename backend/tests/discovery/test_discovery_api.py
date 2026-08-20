"""API-level tests for /api/jobs/discover-company and
/api/jobs/discover-company/add-to-queue - exercises the real FastAPI
route -> CompanyDiscoveryService -> Playwright stack, the same way a
real client would. The search provider is swapped for a fake one
pointed at local fixture pages (see tests/discovery/conftest.py) so no
real network search or external company website is used.
"""
import pytest_asyncio

from app.api.deps import get_browser_manager, get_company_search_provider, get_session_store
from app.browser.browser_service import SessionStore
from app.browser.manager import BrowserManager
from app.core.config import get_settings
from app.discovery.search_provider import CompanySearchProvider, CompanySearchResult
from app.main import app


class _FakeSearchProvider(CompanySearchProvider):
    def __init__(self):
        self.by_company: dict[str, list[CompanySearchResult]] = {}

    async def search(self, company_name: str) -> list[CompanySearchResult]:
        return self.by_company.get(company_name, [])


@pytest_asyncio.fixture(autouse=True)
async def _fresh_browser_manager_per_test():
    """See tests/browser/test_browser_api.py's identical fixture for why
    this is needed (function-scoped event loop vs. a process-wide
    Playwright singleton)."""
    manager = BrowserManager(get_settings())
    store = SessionStore()
    app.dependency_overrides[get_browser_manager] = lambda: manager
    app.dependency_overrides[get_session_store] = lambda: store
    yield
    await manager.shutdown()
    app.dependency_overrides.pop(get_browser_manager, None)
    app.dependency_overrides.pop(get_session_store, None)


@pytest_asyncio.fixture
async def fake_search_provider():
    provider = _FakeSearchProvider()
    app.dependency_overrides[get_company_search_provider] = lambda: provider
    yield provider
    app.dependency_overrides.pop(get_company_search_provider, None)


async def test_discover_company_returns_verified_result(client, fake_search_provider, official_fixture_server_url):
    fake_search_provider.by_company["Acme Robotics"] = [
        CompanySearchResult(
            title="Acme Robotics",
            url=f"{official_fixture_server_url}/home_internal_careers.html",
            snippet="",
            domain="acmerobotics.com",
        )
    ]

    response = await client.post("/api/jobs/discover-company", json={"company_names": ["Acme Robotics"]})
    assert response.status_code == 200
    body = response.json()
    assert len(body["results"]) == 1
    result = body["results"][0]
    assert result["official_domain"] == "acmerobotics.com"
    assert result["requires_human_review"] is False
    assert result["career_source_type"] == "official_site"
    assert any(job["title"] == "Senior Backend Engineer" for job in result["discovered_jobs"])


async def test_discover_company_ambiguous_result_lists_candidates(
    client, fake_search_provider, official_fixture_server_url
):
    fake_search_provider.by_company["Acme Robotics"] = [
        CompanySearchResult(
            title="Acme Robotics",
            url=f"{official_fixture_server_url}/home_internal_careers.html",
            snippet="",
            domain="acmerobotics.com",
        ),
        CompanySearchResult(
            title="Acme Robotics",
            url=f"{official_fixture_server_url}/home_internal_jobs.html",
            snippet="",
            domain="acmerobotics.io",
        ),
    ]

    response = await client.post("/api/jobs/discover-company", json={"company_names": ["Acme Robotics"]})
    body = response.json()["results"][0]
    assert body["requires_human_review"] is True
    assert len(body["candidates"]) == 2


async def test_discover_company_unfindable_company_requires_review(client, fake_search_provider):
    fake_search_provider.by_company["Nonexistent Inc"] = []
    response = await client.post("/api/jobs/discover-company", json={"company_names": ["Nonexistent Inc"]})
    body = response.json()["results"][0]
    assert body["official_domain"] is None
    assert body["requires_human_review"] is True


async def test_discover_company_rejects_chosen_domain_with_multiple_companies(client, fake_search_provider):
    response = await client.post(
        "/api/jobs/discover-company",
        json={"company_names": ["Acme", "Globex"], "chosen_domain": "acme.com"},
    )
    assert response.status_code == 400


async def test_discover_company_processes_batch_sequentially(client, fake_search_provider, official_fixture_server_url):
    fake_search_provider.by_company["Acme Robotics"] = [
        CompanySearchResult(
            title="Acme Robotics",
            url=f"{official_fixture_server_url}/home_internal_careers.html",
            snippet="",
            domain="acmerobotics.com",
        )
    ]
    fake_search_provider.by_company["Unknown Co"] = []

    response = await client.post(
        "/api/jobs/discover-company", json={"company_names": ["Acme Robotics", "Unknown Co"]}
    )
    body = response.json()["results"]
    assert len(body) == 2
    assert body[0]["company_name"] == "Acme Robotics"
    assert body[0]["requires_human_review"] is False
    assert body[1]["company_name"] == "Unknown Co"
    assert body[1]["requires_human_review"] is True


async def test_add_discovered_jobs_to_queue_reuses_existing_queue(
    client, fake_search_provider, official_fixture_server_url
):
    fake_search_provider.by_company["Acme Robotics"] = [
        CompanySearchResult(
            title="Acme Robotics",
            url=f"{official_fixture_server_url}/home_internal_careers.html",
            snippet="",
            domain="acmerobotics.com",
        )
    ]
    discover_response = await client.post("/api/jobs/discover-company", json={"company_names": ["Acme Robotics"]})
    jobs = discover_response.json()["results"][0]["discovered_jobs"]
    assert jobs

    add_response = await client.post(
        "/api/jobs/discover-company/add-to-queue", json={"job_urls": [j["job_url"] for j in jobs]}
    )
    assert add_response.status_code == 201
    results = add_response.json()["results"]
    assert all(r["created"] for r in results)

    queue_response = await client.get("/api/jobs/queue")
    queued_urls = {item["job_url"] for item in queue_response.json()}
    assert jobs[0]["job_url"] in queued_urls

    # Adding the same jobs again must be rejected as duplicates - reuses
    # Phase 6A's existing URL-normalization/duplicate-detection exactly.
    dup_response = await client.post(
        "/api/jobs/discover-company/add-to-queue", json={"job_urls": [jobs[0]["job_url"]]}
    )
    assert dup_response.json()["results"][0]["created"] is False
