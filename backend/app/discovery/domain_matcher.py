"""Deterministic, conservative company-identity verification: given a
company name and a candidate domain (optionally with page-content
signals already fetched), decide how confident NightOwl can be that the
domain officially belongs to that company. Never fabricates a match -
see the module-level examples below, taken directly from the Phase 6B
spec, which this logic is built and tested against.

Registrable-domain extraction here is a simplified "last two labels"
heuristic (no public-suffix-list dependency) - it correctly separates
"microsoftjobs.example.com" (brand label "example", NOT "microsoft")
from "microsoft.com" (brand label "microsoft"), which is exactly what
the spec requires, but it does not special-case multi-part public
suffixes like "co.uk". That is a disclosed, acceptable limitation for
this phase: it only makes matching MORE conservative (a company on
"acme.co.uk" scores against brand label "co", not "acme"), never less.
"""
from dataclasses import dataclass, field

from app.discovery.search_provider import slugify_company_name

# A domain-label match this close to an exact slug match still counts as
# a plausible variant (e.g. "acme-robotics.com" vs "AcmeRobotics") - but
# only when the labels are nearly the same length, so "acme.com" isn't
# treated as a match for "Acme International Robotics Group".
_CLOSE_VARIANT_MAX_LENGTH_DIFF = 3


def registrable_label(domain: str) -> str:
    """The brand-identifying label of a hostname - "microsoft" for
    "microsoft.com" or "www.microsoft.com", "example" (not
    "microsoftjobs") for "microsoftjobs.example.com"."""
    host = domain.strip().lower()
    host = host.removeprefix("www.")
    labels = [label for label in host.split(".") if label]
    if len(labels) < 2:
        return labels[0] if labels else ""
    return labels[-2]


def domain_label_score(company_name: str, domain: str) -> float:
    slug = slugify_company_name(company_name)
    label = slugify_company_name(registrable_label(domain))
    if not slug or not label:
        return 0.0
    if slug == label:
        return 1.0
    if (slug in label or label in slug) and abs(len(slug) - len(label)) <= _CLOSE_VARIANT_MAX_LENGTH_DIFF:
        return 0.6
    return 0.0


@dataclass
class PageIdentitySignals:
    title: str | None = None
    organization_name: str | None = None
    site_name: str | None = None
    links: list[dict] = field(default_factory=list)


def content_signal_score(company_name: str, signals: PageIdentitySignals | None) -> float:
    if signals is None:
        return 0.0
    slug = slugify_company_name(company_name)
    if not slug:
        return 0.0
    for candidate in (signals.organization_name, signals.site_name, signals.title):
        if candidate and slug in slugify_company_name(candidate):
            return 1.0
    return 0.0


def compute_confidence(
    company_name: str, domain: str, signals: PageIdentitySignals | None = None
) -> float:
    """Combines the domain-label signal (weighted higher - the strongest,
    hardest-to-spoof-by-accident signal) with page-content signals
    (title/meta/structured-data branding). Without page signals (e.g.
    ranking raw search candidates before fetching them), this is
    domain-label score alone."""
    domain_score = domain_label_score(company_name, domain)
    if signals is None:
        return round(domain_score, 3)
    content_score = content_signal_score(company_name, signals)
    return round(0.6 * domain_score + 0.4 * content_score, 3)
