"""Result shapes returned by CompanyDiscoveryService - see the Phase 6B
spec's CompanyDiscoveryResult definition."""
from dataclasses import dataclass, field

from app.discovery.job_discovery import DiscoveredJob


@dataclass
class DomainCandidate:
    title: str
    url: str
    domain: str
    confidence: float


@dataclass
class CompanyDiscoveryResult:
    company_name: str
    official_domain: str | None = None
    careers_url: str | None = None
    career_source_type: str | None = None
    confidence: float = 0.0
    discovered_jobs: list[DiscoveredJob] = field(default_factory=list)
    requires_human_review: bool = False
    review_reason: str | None = None
    # Populated when requires_human_review is True because company
    # identity itself (not just the careers page) couldn't be
    # established - lets the UI show "pick the right one" candidates.
    candidates: list[DomainCandidate] = field(default_factory=list)
    from_cache: bool = False
