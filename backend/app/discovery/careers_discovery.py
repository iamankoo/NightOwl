"""Given a verified official-domain page's links, find the company's
careers/jobs page - and, once there, recognize whether it is hosted on
the official domain or on a known external ATS (Greenhouse, Lever,
Workday, Ashby, SmartRecruiters, ...). Never assumes a fixed path like
"/careers" exists; only ever follows a link that was actually found on
the already-verified official page (so an external ATS destination is,
by construction, "linked FROM the official domain" - see the Phase 6B
spec's ATS-verification requirement).
"""
import re
from dataclasses import dataclass
from urllib.parse import urlparse

from app.models.company import CareerSourceType

_CAREER_LINK_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bcareers?\b",
        r"\bjobs?\b",
        r"\bjoin\s+us\b",
        r"\bwork\s+with\s+us\b",
        r"\bopen\s+positions?\b",
        r"\bopen\s+roles?\b",
        r"\bvacanc(y|ies)\b",
        r"\bopportunit(y|ies)\b",
        r"we.?re\s+hiring",
        r"\blife\s+at\b",
    )
]

# Suffix-matched against the resulting page's hostname after following a
# careers link - an ATS destination is recognized by its own domain,
# never by "the company name appears somewhere on the page" (which any
# arbitrary aggregator page could also satisfy).
_ATS_DOMAIN_SUFFIXES: dict[str, CareerSourceType] = {
    "greenhouse.io": CareerSourceType.GREENHOUSE,
    "grnh.se": CareerSourceType.GREENHOUSE,
    "lever.co": CareerSourceType.LEVER,
    "myworkdayjobs.com": CareerSourceType.WORKDAY,
    "myworkday.com": CareerSourceType.WORKDAY,
    "ashbyhq.com": CareerSourceType.ASHBY,
    "smartrecruiters.com": CareerSourceType.SMARTRECRUITERS,
    "icims.com": CareerSourceType.OTHER_VERIFIED,
    "successfactors.com": CareerSourceType.OTHER_VERIFIED,
}

# Deterministic fallback paths, tried only when no careers-style link is
# found in the page's own navigation/link graph - never assumed to exist,
# each candidate is actually fetched and only accepted if it resolves.
FALLBACK_CAREERS_PATHS = (
    "/careers",
    "/career",
    "/jobs",
    "/join-us",
    "/about/careers",
    "/company/careers",
    "/en/careers",
)


@dataclass
class CareersLinkCandidate:
    href: str
    text: str
    score: int


def rank_careers_links(links: list[dict]) -> list[CareersLinkCandidate]:
    """Ranks a page's links by how strongly their visible text matches a
    careers/jobs phrase - highest first. Links with no match are dropped
    entirely (never guessed)."""
    ranked = []
    for link in links:
        text = (link.get("text") or "").strip()
        if not text or len(text) > 60:
            continue
        score = sum(1 for pattern in _CAREER_LINK_PATTERNS if pattern.search(text))
        if score > 0:
            ranked.append(CareersLinkCandidate(href=link["href"], text=text, score=score))
    ranked.sort(key=lambda c: c.score, reverse=True)
    return ranked


def classify_career_source(careers_url: str, official_domain: str) -> CareerSourceType | None:
    """None means "resolved to some external domain NightOwl doesn't
    recognize as either the official site or a known ATS" - the caller
    must route this to human review rather than silently accepting it."""
    host = urlparse(careers_url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    official = official_domain.lower()
    if host == official or host.endswith(f".{official}"):
        return CareerSourceType.OFFICIAL_SITE
    for suffix, source_type in _ATS_DOMAIN_SUFFIXES.items():
        if host == suffix or host.endswith(f".{suffix}"):
            return source_type
    return None
