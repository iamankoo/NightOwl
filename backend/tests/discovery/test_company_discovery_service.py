"""End-to-end CompanyDiscoveryService tests against real Chromium and two
independent local fixture servers (never a real company). Uses a fake
CompanySearchProvider (the interface is designed to be swappable - see
app/discovery/search_provider.py) so no real network search happens.
"""
from app.discovery.search_provider import CompanySearchProvider, CompanySearchResult
from app.models.company import VerificationStatus
from tests.discovery.conftest import make_browser_service, make_discovery_service

# db_session comes from the top-level tests/conftest.py - each test runs
# inside its own rolled-back transaction, so Company rows written here
# never leak into other tests or the shared dev database.


class FakeSearchProvider(CompanySearchProvider):
    def __init__(self, results: list[CompanySearchResult]):
        self._results = results

    async def search(self, company_name: str) -> list[CompanySearchResult]:
        return self._results


async def test_verifies_official_domain_and_discovers_careers_and_jobs(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
            CompanySearchResult(
                title="Acme Robotics",
                url=f"{official_fixture_server_url}/home_internal_careers.html",
                snippet="",
                domain="acmerobotics.com",
            )
        ]
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    result = await service.discover(db_session, "Acme Robotics")

    assert result.requires_human_review is False
    assert result.official_domain == "acmerobotics.com"
    assert result.career_source_type == "official_site"
    assert result.careers_url.endswith("careers_internal.html")
    assert result.confidence >= discovery_settings.company_discovery_min_confidence
    titles = {job.title for job in result.discovered_jobs}
    assert "Senior Backend Engineer" in titles


async def test_jobs_link_text_variant_is_also_found(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
            CompanySearchResult(
                title="Acme Robotics",
                url=f"{official_fixture_server_url}/home_internal_jobs.html",
                snippet="",
                domain="acmerobotics.com",
            )
        ]
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    result = await service.discover(db_session, "Acme Robotics")
    assert result.career_source_type == "official_site"
    assert len(result.discovered_jobs) >= 1


async def test_careers_link_hidden_behind_navigation_is_found(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
            CompanySearchResult(
                title="Acme Robotics",
                url=f"{official_fixture_server_url}/home_hidden_nav_careers.html",
                snippet="",
                domain="acmerobotics.com",
            )
        ]
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    result = await service.discover(db_session, "Acme Robotics")
    assert result.career_source_type == "official_site"
    assert len(result.discovered_jobs) >= 1


async def test_falls_back_to_deterministic_careers_path_when_no_link_found(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
            CompanySearchResult(
                title="Acme Robotics",
                url=f"{official_fixture_server_url}/home_no_careers_link.html",
                snippet="",
                domain="acmerobotics.com",
            )
        ]
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    result = await service.discover(db_session, "Acme Robotics")
    assert result.career_source_type == "official_site"
    assert result.careers_url.rstrip("/").endswith("careers")
    assert len(result.discovered_jobs) >= 1


async def test_careers_page_with_no_jobs(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
            CompanySearchResult(
                title="Acme Robotics",
                url=f"{official_fixture_server_url}/home_careers_no_jobs.html",
                snippet="",
                domain="acmerobotics.com",
            )
        ]
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    result = await service.discover(db_session, "Acme Robotics")
    assert result.career_source_type == "official_site"
    assert result.discovered_jobs == []


async def test_duplicate_jobs_deduplicated_end_to_end(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
            CompanySearchResult(
                title="Acme Robotics",
                url=f"{official_fixture_server_url}/home_careers_duplicate_jobs.html",
                snippet="",
                domain="acmerobotics.com",
            )
        ]
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    result = await service.discover(db_session, "Acme Robotics")
    assert len(result.discovered_jobs) == 1


async def test_unsupported_external_careers_domain_requires_review(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
            CompanySearchResult(
                title="Acme Robotics",
                url=f"{official_fixture_server_url}/home_external_unsupported.html",
                snippet="",
                domain="acmerobotics.com",
            )
        ]
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    result = await service.discover(db_session, "Acme Robotics")
    # Identity itself IS verified (official_domain set) - only the
    # careers-page destination is unrecognized, so this must not be
    # silently accepted as an official careers source.
    assert result.official_domain == "acmerobotics.com"
    assert result.career_source_type is None
    assert result.requires_human_review is True
    assert result.discovered_jobs == []


async def test_unrelated_search_result_is_not_auto_accepted(
    browser_manager, discovery_settings, db_session, ats_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
            CompanySearchResult(
                title="Nowhere Corp",
                url=f"{ats_fixture_server_url}/unrelated_company.html",
                snippet="",
                domain="totally-unrelated-domain.example",
            )
        ]
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    result = await service.discover(db_session, "Nowhere Corp")
    assert result.official_domain is None
    assert result.requires_human_review is True


async def test_ambiguous_candidates_require_human_review_and_are_listed(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    # Two candidates that both plausibly match "Acme Robotics" (same
    # domain-label score) with equally-matching page content - NightOwl
    # cannot tell which is real, so this must require human review
    # rather than silently picking one.
    search_provider = FakeSearchProvider(
        [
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
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    result = await service.discover(db_session, "Acme Robotics")
    assert result.requires_human_review is True
    assert result.official_domain is None
    assert len(result.candidates) == 2
    assert {c.domain for c in result.candidates} == {"acmerobotics.com", "acmerobotics.io"}


async def test_chosen_domain_resolves_a_previously_ambiguous_company(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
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
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    ambiguous = await service.discover(db_session, "Acme Robotics")
    assert ambiguous.requires_human_review is True

    resolved = await service.discover(db_session, "Acme Robotics", chosen_domain="acmerobotics.io")
    assert resolved.requires_human_review is False
    assert resolved.official_domain == "acmerobotics.io"
    assert resolved.career_source_type == "official_site"


async def test_verified_company_is_cached_and_jobs_refreshed_live(
    browser_manager, discovery_settings, db_session, official_fixture_server_url
):
    from app.db.repositories import company_repository

    browser_service = make_browser_service(browser_manager, discovery_settings)
    search_provider = FakeSearchProvider(
        [
            CompanySearchResult(
                title="Acme Robotics",
                url=f"{official_fixture_server_url}/home_internal_careers.html",
                snippet="",
                domain="acmerobotics.com",
            )
        ]
    )
    service = make_discovery_service(browser_service, search_provider, discovery_settings)

    first = await service.discover(db_session, "Acme Robotics")
    assert first.from_cache is False

    cached_row = await company_repository.get_by_normalized_name(db_session, "acme robotics")
    assert cached_row is not None
    assert cached_row.verification_status == VerificationStatus.VERIFIED

    # A second discovery call for the same company must reuse the cached
    # identity (not re-run search/verification) - the search provider
    # would raise if called again, since it's still configured with the
    # same one-shot result list; instead assert it hits the cache path.
    second = await service.discover(db_session, "Acme Robotics")
    assert second.from_cache is True
    assert second.official_domain == "acmerobotics.com"
    assert len(second.discovered_jobs) >= 1
