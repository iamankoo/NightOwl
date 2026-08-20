"""A single page.evaluate() extraction of company-identity signals (page
title, JSON-LD Organization name, og:site_name) and every visible link on
the page - mirrors app/jobs/job_extractor.py's design (one deterministic
JS round trip per page, operating on the same Playwright Page a
BrowserService session already has open). This is a distinct concern
from JobDescriptionExtractor (which extracts a single JobPosting, not
company/organization identity or a page's link graph), so it is its own
small extractor rather than overloading that one.
"""
from playwright.async_api import Page

from app.discovery.domain_matcher import PageIdentitySignals

_SIGNALS_JS = """
() => {
    function parseJsonLd() {
        const scripts = Array.from(document.querySelectorAll('script[type="application/ld+json"]'));
        const parsed = [];
        for (const el of scripts) {
            try { parsed.push(JSON.parse(el.textContent)); } catch (e) {}
        }
        return parsed;
    }
    function findOrganization(nodes) {
        for (const node of nodes) {
            if (Array.isArray(node)) {
                const found = findOrganization(node);
                if (found) return found;
                continue;
            }
            if (!node || typeof node !== 'object') continue;
            const type = node['@type'];
            if (type === 'Organization' || (Array.isArray(type) && type.includes('Organization'))) return node;
            if (Array.isArray(node['@graph'])) {
                const found = findOrganization(node['@graph']);
                if (found) return found;
            }
        }
        return null;
    }
    const org = findOrganization(parseJsonLd());
    const meta = {};
    document.querySelectorAll('meta[property], meta[name]').forEach((m) => {
        const key = m.getAttribute('property') || m.getAttribute('name');
        const content = m.getAttribute('content');
        if (key && content) meta[key.toLowerCase()] = content;
    });
    const links = Array.from(document.querySelectorAll('a[href]'))
        .map((a) => ({ href: a.href, text: (a.textContent || '').trim() }))
        .filter((l) => l.href && !l.href.startsWith('javascript:') && !l.href.startsWith('mailto:') && !l.href.startsWith('tel:'))
        .slice(0, 500);
    return {
        title: document.title || null,
        organization_name: org ? (org.name || null) : null,
        site_name: meta['og:site_name'] || null,
        links,
        url: window.location.href,
    };
}
"""


async def extract_page_signals(page: Page) -> tuple[PageIdentitySignals, list[dict], str]:
    """Returns (identity signals, all links [{href, text}], resolved page
    URL)."""
    raw = await page.evaluate(_SIGNALS_JS)
    signals = PageIdentitySignals(
        title=raw.get("title"),
        organization_name=raw.get("organization_name"),
        site_name=raw.get("site_name"),
        links=raw.get("links") or [],
    )
    return signals, raw.get("links") or [], raw.get("url") or page.url
