"""Pydantic request/response schemas for the company-discovery API."""
from pydantic import BaseModel, Field


class RoleFilter(BaseModel):
    """Reserved for a later phase - accepted and validated here (data
    model/config only, per the Phase 6B spec) but NOT YET applied to
    discovered_jobs. When absent/empty, discovery always returns every
    job it found, unfiltered - NightOwl never invents a default
    preference. Wiring this into job_discovery.py's extraction/filtering
    is deliberately out of scope for this phase."""

    keywords: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    remote_preference: str | None = None  # "remote" | "hybrid" | "office"
    experience_level: str | None = None


class DiscoverCompanyRequest(BaseModel):
    # Sequential batch support (see the Phase 6B spec) - a single-entry
    # list is the common case (the dashboard's one-company input).
    company_names: list[str] = Field(min_length=1, max_length=20)
    # Only meaningful when company_names has exactly one entry - resolves
    # a previously-ambiguous company to the human-chosen domain and
    # continues discovery (see the Phase 6B spec's review-UI flow).
    chosen_domain: str | None = None
    force_refresh: bool = False
    filters: RoleFilter | None = None


class DiscoveredJobRead(BaseModel):
    title: str
    location: str | None
    employment_type: str | None
    job_url: str
    application_url: str | None
    source: str
    date_posted: str | None


class DomainCandidateRead(BaseModel):
    title: str
    url: str
    domain: str
    confidence: float


class CompanyDiscoveryResponse(BaseModel):
    company_name: str
    official_domain: str | None
    careers_url: str | None
    career_source_type: str | None
    confidence: float
    discovered_jobs: list[DiscoveredJobRead]
    requires_human_review: bool
    review_reason: str | None
    candidates: list[DomainCandidateRead]
    from_cache: bool


class DiscoverCompanyBatchResponse(BaseModel):
    results: list[CompanyDiscoveryResponse]


class AddDiscoveredJobsRequest(BaseModel):
    job_urls: list[str] = Field(min_length=1, max_length=100)
