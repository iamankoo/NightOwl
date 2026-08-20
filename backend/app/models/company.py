"""A verified (or attempted) company/career-source discovery result -
the persistent cache behind CompanyDiscoveryService (see
app/discovery/company_discovery_service.py). Keyed by the normalized
company name the user typed in, so re-discovering the same company reuses
this row instead of re-searching/re-verifying every time (subject to
Settings.company_discovery_cache_ttl_hours - see verified_at).

One row per company name - there is no separate CompanyCareerSource
table because this phase only ever resolves a single official career
source per company; a genuine need for multiple career sources per
company (e.g. region-specific ATSes) does not exist yet, so it is not
built speculatively.
"""
import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class CareerSourceType(str, enum.Enum):
    OFFICIAL_SITE = "official_site"
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    WORKDAY = "workday"
    ASHBY = "ashby"
    SMARTRECRUITERS = "smartrecruiters"
    OTHER_VERIFIED = "other_verified"


class VerificationStatus(str, enum.Enum):
    VERIFIED = "verified"
    AMBIGUOUS_REVIEW_REQUIRED = "ambiguous_review_required"
    UNVERIFIED = "unverified"


def _enum_column(enum_cls, name: str):
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        values_callable=lambda ec: [m.value for m in ec],
    )


class Company(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "companies"

    # Exactly what the user typed (e.g. "Microsoft") - never mutated.
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Lowercased/trimmed - the actual cache lookup key. Capped well under
    # the MySQL utf8mb4 indexed-VARCHAR limit that has bitten this project
    # twice already (see job_queue_items.normalized_url).
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    official_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    careers_url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    career_source_type: Mapped[CareerSourceType | None] = mapped_column(
        _enum_column(CareerSourceType, "career_source_type"), nullable=True
    )
    verification_status: Mapped[VerificationStatus] = mapped_column(
        _enum_column(VerificationStatus, "company_verification_status"),
        nullable=False,
        default=VerificationStatus.UNVERIFIED,
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON-encoded list of candidate {title,url,snippet,domain,confidence}
    # dicts - kept so a re-fetch of an AMBIGUOUS_REVIEW_REQUIRED company
    # can show the same candidates without re-searching.
    candidates_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
