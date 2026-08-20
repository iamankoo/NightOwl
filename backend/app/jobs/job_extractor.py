"""Deterministic job-posting extraction from the current page - company,
role, location, employment type, salary, a best-effort raw description,
and application-link candidates. Mirrors app/browser/page_inspector.py's
design: a single page.evaluate() round trip, operating on the same
Playwright Page a BrowserService session already has open (see
BrowserService.get_page) - no second Playwright implementation.

Schema.org JSON-LD JobPosting structured data is preferred when present
(reliable, machine-authored) over noisy DOM/meta-tag guessing. AI is
deliberately NOT used here - the existing JobAnalyzer (app/agents/
services/job_analyzer.py) is reused, unchanged, for the actual
AI-assisted structured breakdown (required skills, responsibilities,
qualifications, ...) of whatever raw description text this module
extracts. This module never fabricates a company or role: if no reliable
signal exists, the field is left None so JobProcessor can route the item
to human review rather than guess.
"""
import re
from dataclasses import dataclass, field

from playwright.async_api import Page

from app.browser.exceptions import PageTimeoutError

_EXTRACTION_JS = """
() => {
    function parseJsonLd() {
        const scripts = Array.from(document.querySelectorAll('script[type="application/ld+json"]'));
        const parsed = [];
        for (const el of scripts) {
            try {
                parsed.push(JSON.parse(el.textContent));
            } catch (e) {
                // Malformed JSON-LD is common in the wild - skip, don't fail extraction.
            }
        }
        return parsed;
    }

    function isJobPosting(node) {
        if (!node || typeof node !== 'object') return false;
        const type = node['@type'];
        return type === 'JobPosting' || (Array.isArray(type) && type.includes('JobPosting'));
    }

    function findJobPosting(nodes) {
        for (const node of nodes) {
            if (Array.isArray(node)) {
                const found = findJobPosting(node);
                if (found) return found;
                continue;
            }
            if (!node || typeof node !== 'object') continue;
            if (isJobPosting(node)) return node;
            if (Array.isArray(node['@graph'])) {
                const found = findJobPosting(node['@graph']);
                if (found) return found;
            }
        }
        return null;
    }

    const jsonLdNodes = parseJsonLd();
    const jobPosting = findJobPosting(jsonLdNodes);

    const meta = {};
    document.querySelectorAll('meta[property], meta[name]').forEach((m) => {
        const key = m.getAttribute('property') || m.getAttribute('name');
        const content = m.getAttribute('content');
        if (key && content) meta[key.toLowerCase()] = content;
    });

    const h1 = document.querySelector('h1');
    const mainEl = document.querySelector('main') || document.querySelector('article') || document.body;

    const applyPhrases = ['apply now', 'apply for this job', 'easy apply', 'start application', 'apply here', 'apply'];
    const applyLinks = Array.from(document.querySelectorAll('a[href]'))
        .map((a) => ({ href: a.href, text: (a.textContent || '').trim().toLowerCase() }))
        .filter((l) => applyPhrases.some((p) => l.text.includes(p)) && l.href && !l.href.startsWith('javascript:'));

    // Best-effort deterministic section splitting: find headings whose
    // text mentions a known section keyword, and collect the text of
    // sibling/following elements until the next heading.
    const sectionKeywords = {
        requirements: /requirements?/i,
        responsibilities: /responsibilit/i,
        qualifications: /qualifications?/i,
    };
    const headingEls = Array.from(document.querySelectorAll('h1, h2, h3, h4, strong, b'));
    const sections = {};
    for (const [key, pattern] of Object.entries(sectionKeywords)) {
        const heading = headingEls.find((el) => pattern.test((el.textContent || '').trim()) && (el.textContent || '').trim().length < 60);
        if (!heading) continue;
        let text = '';
        let node = heading.nextElementSibling;
        let guard = 0;
        while (node && guard < 10) {
            const tag = node.tagName ? node.tagName.toLowerCase() : '';
            if (['h1', 'h2', 'h3', 'h4'].includes(tag)) break;
            text += (node.innerText || '') + '\\n';
            node = node.nextElementSibling;
            guard += 1;
        }
        if (text.trim()) sections[key] = text.trim().slice(0, 4000);
    }

    return {
        job_posting: jobPosting,
        title: document.title || null,
        h1: h1 ? h1.textContent.trim() : null,
        meta,
        main_text: (mainEl && mainEl.innerText ? mainEl.innerText : (document.body.innerText || '')).slice(0, 20000),
        apply_links: applyLinks.slice(0, 10),
        sections,
        url: window.location.href,
    };
}
"""

_SITE_NAME_SEPARATORS = re.compile(r"\s*[|\-–—]\s*")


@dataclass
class ApplyLinkCandidate:
    href: str
    text: str


@dataclass
class ExtractedJob:
    company: str | None = None
    role_title: str | None = None
    description: str | None = None
    location: str | None = None
    employment_type: str | None = None
    salary: str | None = None
    requirements_text: str | None = None
    responsibilities_text: str | None = None
    qualifications_text: str | None = None
    application_url_candidates: list[ApplyLinkCandidate] = field(default_factory=list)
    source: str = "dom"  # "json_ld" | "dom"
    page_url: str = ""


def _strip_html(text: str | None) -> str | None:
    if not text:
        return None
    # JSON-LD description fields are frequently HTML - strip tags with a
    # bounded regex rather than pulling in a full HTML parser dependency
    # for this one field.
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or None


def _job_posting_field(job_posting: dict, *keys: str) -> str | None:
    value = job_posting
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        return None
    return str(value).strip() if value else None


def _format_salary(job_posting: dict) -> str | None:
    base_salary = job_posting.get("baseSalary")
    if not isinstance(base_salary, dict):
        return None
    value = base_salary.get("value")
    currency = base_salary.get("currency") or ""
    if isinstance(value, dict):
        min_v, max_v = value.get("minValue"), value.get("maxValue")
        unit = value.get("unitText") or ""
        if min_v and max_v:
            return f"{currency} {min_v}-{max_v} {unit}".strip()
        if value.get("value"):
            return f"{currency} {value['value']} {unit}".strip()
    elif value:
        return f"{currency} {value}".strip()
    return None


def _clean_title(raw_title: str | None) -> str | None:
    if not raw_title:
        return None
    # "<Role> - <Company> | Careers" -> "<Role>": keep only the first
    # segment, the most reliable part of a <title> tag across sites.
    return _SITE_NAME_SEPARATORS.split(raw_title.strip())[0].strip() or None


class JobDescriptionExtractor:
    """Stateless - operates on whatever Page it's given (the same Page a
    BrowserService session already has open)."""

    async def extract(self, page: Page) -> ExtractedJob:
        try:
            raw = await page.evaluate(_EXTRACTION_JS)
        except Exception as exc:
            raise PageTimeoutError(f"Failed to extract job posting: {exc}") from exc

        job_posting = raw.get("job_posting")
        apply_links = [
            ApplyLinkCandidate(href=link["href"], text=link["text"]) for link in raw.get("apply_links") or []
        ]

        if isinstance(job_posting, dict):
            company = _job_posting_field(job_posting, "hiringOrganization", "name")
            role_title = _job_posting_field(job_posting, "title") or _clean_title(raw.get("title"))
            description = _strip_html(_job_posting_field(job_posting, "description"))
            location = _job_posting_field(
                job_posting, "jobLocation", "address", "addressLocality"
            ) or _job_posting_field(job_posting, "jobLocation", "address", "addressCountry")
            employment_type = _job_posting_field(job_posting, "employmentType")
            salary = _format_salary(job_posting)
            source = "json_ld"
        else:
            company = raw.get("meta", {}).get("og:site_name")
            # Deliberately H1 only, never the bare <title> tag - a page
            # title like "Careers" or "Jobs at Acme" is common and would
            # be fabricating a role, not extracting one. See the "never
            # fabricate company or role" rule in this module's docstring.
            role_title = _clean_title(raw.get("h1"))
            description = raw.get("meta", {}).get("og:description") or raw.get("main_text")
            location = None
            employment_type = None
            salary = None
            source = "dom"

        sections = raw.get("sections") or {}
        return ExtractedJob(
            company=company,
            role_title=role_title,
            description=description,
            location=location,
            employment_type=employment_type,
            salary=salary,
            requirements_text=sections.get("requirements"),
            responsibilities_text=sections.get("responsibilities"),
            qualifications_text=sections.get("qualifications"),
            application_url_candidates=apply_links,
            source=source,
            page_url=raw.get("url") or page.url,
        )
