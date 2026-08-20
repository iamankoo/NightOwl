"""Deterministic job-listing extraction from a careers/ATS page - reads
job cards directly off the listing page (title, best-effort location and
employment type from the surrounding row text, and the job's own link)
without visiting every individual job's detail page, which keeps
discovery polite (see Settings.company_discovery_navigation_delay_seconds
and the "rate limiting" requirement in the Phase 6B spec) since most ATS
listing pages (Greenhouse, Lever, ...) already show title+location for
every open role on one page.

This intentionally does not reuse JobDescriptionExtractor - that module
extracts a single JobPosting from a single job's own page (JSON-LD/DOM),
a different shape of problem from scanning a LISTING page for many
job-card links. JobDescriptionExtractor is still reused, unchanged,
wherever NightOwl needs the details of one specific job page (existing
job-queue processing in app/jobs/processor.py).
"""
import re
from dataclasses import dataclass

from playwright.async_api import Page

_LISTING_JS = """
() => {
    const anchors = Array.from(document.querySelectorAll('a[href]'));
    const seen = new Set();
    const jobs = [];
    for (const a of anchors) {
        const href = a.href;
        if (!href || href.startsWith('javascript:') || href.startsWith('mailto:') || href.startsWith('tel:')) continue;
        if (seen.has(href)) continue;
        const text = (a.textContent || '').trim();
        if (!text) continue;
        const row = a.closest('li, tr, article, [class*="job"], [class*="posting"], [class*="opening"], [class*="listing"]') || a.parentElement;
        const rowText = row ? (row.innerText || '').trim().slice(0, 300) : '';
        seen.add(href);
        jobs.push({ href, text, rowText });
    }
    return { jobs: jobs.slice(0, 500), url: window.location.href };
}
"""

_NAV_STOPWORDS = {
    "home",
    "about",
    "about us",
    "contact",
    "contact us",
    "privacy",
    "privacy policy",
    "terms",
    "terms of service",
    "login",
    "log in",
    "sign in",
    "sign up",
    "cookie policy",
    "cookies",
    "careers",
    "career",
    "jobs",
    "join us",
    "back to search",
    "back to jobs",
    "back to job listings",
}

_LOCATION_PATTERN = re.compile(
    r"\b(Remote|Hybrid|On[- ]?site)\b|"
    r"\b([A-Z][a-zA-Z.]+(?:\s[A-Z][a-zA-Z.]+)*,\s?[A-Z]{2,}(?:,\s?[A-Za-z .]+)?)\b"
)
_EMPLOYMENT_TYPE_PATTERN = re.compile(
    r"\b(Full[- ]?Time|Part[- ]?Time|Contract|Internship|Temporary|Freelance)\b", re.IGNORECASE
)


@dataclass
class DiscoveredJob:
    title: str
    location: str | None
    employment_type: str | None
    job_url: str
    application_url: str | None
    source: str
    date_posted: str | None = None


def _looks_like_chrome(text: str) -> bool:
    return text.strip().lower() in _NAV_STOPWORDS


def _extract_location(row_text: str) -> str | None:
    match = _LOCATION_PATTERN.search(row_text)
    if not match:
        return None
    return (match.group(1) or match.group(2) or "").strip() or None


def _extract_employment_type(row_text: str) -> str | None:
    match = _EMPLOYMENT_TYPE_PATTERN.search(row_text)
    return match.group(1).strip() if match else None


async def discover_jobs_on_listing_page(
    page: Page, source: str, max_jobs: int, current_page_url: str | None = None
) -> list[DiscoveredJob]:
    raw = await page.evaluate(_LISTING_JS)
    current_url = current_page_url or raw.get("url") or page.url

    jobs: list[DiscoveredJob] = []
    seen_urls: set[str] = set()
    for entry in raw.get("jobs") or []:
        href = entry["href"]
        text = entry["text"]
        if href == current_url or href in seen_urls:
            continue
        if _looks_like_chrome(text):
            continue
        seen_urls.add(href)
        row_text = entry.get("rowText") or ""
        # The row's innerText includes the anchor's own title text (they
        # share the same container) - strip it first so the location/
        # employment-type regexes never accidentally swallow capitalized
        # words from the job TITLE (e.g. "Engineer") into the location.
        context_text = row_text.removeprefix(text)
        jobs.append(
            DiscoveredJob(
                title=text,
                location=_extract_location(context_text),
                employment_type=_extract_employment_type(context_text),
                job_url=href,
                application_url=href,
                source=source,
            )
        )
        if len(jobs) >= max_jobs:
            break
    return jobs
