"""Real-Chromium tests for job-listing-page extraction, against local
fixture pages (never a real careers site)."""
from app.discovery.job_discovery import discover_jobs_on_listing_page
from tests.discovery.conftest import FIXTURES_DIR


async def test_discovers_multiple_jobs_with_location_and_type(browser_manager):
    context, page = await browser_manager.new_page()
    try:
        await page.goto((FIXTURES_DIR / "official_templates" / "careers_internal.html").as_uri())
        jobs = await discover_jobs_on_listing_page(page, source="official_site", max_jobs=20)
    finally:
        await browser_manager.close_context(context)

    titles = {job.title for job in jobs}
    assert titles == {"Senior Backend Engineer", "Frontend Engineer", "Software Engineering Intern"}
    backend = next(j for j in jobs if j.title == "Senior Backend Engineer")
    assert backend.location == "Bangalore, IN"
    assert backend.employment_type == "Full-Time"
    assert backend.job_url.endswith("job_backend.html")
    assert backend.application_url == backend.job_url
    assert backend.source == "official_site"


async def test_no_jobs_on_a_careers_page_with_no_openings(browser_manager):
    context, page = await browser_manager.new_page()
    try:
        await page.goto((FIXTURES_DIR / "official_templates" / "careers_no_jobs.html").as_uri())
        jobs = await discover_jobs_on_listing_page(page, source="official_site", max_jobs=20)
    finally:
        await browser_manager.close_context(context)

    assert jobs == []


async def test_duplicate_job_links_are_deduplicated(browser_manager):
    context, page = await browser_manager.new_page()
    try:
        await page.goto((FIXTURES_DIR / "official_templates" / "careers_duplicate_jobs.html").as_uri())
        jobs = await discover_jobs_on_listing_page(page, source="official_site", max_jobs=20)
    finally:
        await browser_manager.close_context(context)

    assert len(jobs) == 1
    assert jobs[0].job_url.endswith("job_backend.html")


async def test_max_jobs_is_respected(browser_manager):
    context, page = await browser_manager.new_page()
    try:
        await page.goto((FIXTURES_DIR / "official_templates" / "careers_internal.html").as_uri())
        jobs = await discover_jobs_on_listing_page(page, source="official_site", max_jobs=2)
    finally:
        await browser_manager.close_context(context)

    assert len(jobs) == 2
