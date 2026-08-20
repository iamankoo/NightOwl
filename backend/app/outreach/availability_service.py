"""CandidateAvailabilityService - the ONLY place that reads/interprets
CandidateAvailabilityRule rows (see app/models/candidate_availability_rule.py's
module docstring). Every caller that needs to know "can the candidate
start this opportunity, and when" - the outreach composer, the
availability dashboard, future browser-automation "when can you join?"
answers - must go through here rather than re-deriving the answer from
raw rows or, worse, hardcoding a date. Nothing in this module ever
invents an availability date that isn't already stored as data.
"""
from dataclasses import dataclass
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repositories import availability_rule_repository, profile_repository
from app.models.candidate_availability_rule import CandidateAvailabilityRule, OpportunityType, WorkMode


@dataclass
class AvailabilityResult:
    opportunity_type: OpportunityType
    work_mode: WorkMode
    available: bool
    # None when available is True with no fixed start date (i.e.
    # "immediately") - never a placeholder date.
    availability_date: date | None
    reason: str
    human_review_required: bool
    # "rule" | "profile_fallback" | "unresolved" - which data source (if
    # any) the result came from; used for audit/debugging, not display.
    source: str


def _pick_rule(
    rules: list[CandidateAvailabilityRule], work_mode: WorkMode
) -> CandidateAvailabilityRule | None:
    """An exact work_mode match always wins over a work_mode=NULL
    catch-all rule for the same opportunity_type - see the model's
    docstring. Never inferred/guessed."""
    exact = [r for r in rules if r.work_mode == work_mode]
    if exact:
        return exact[0]
    wildcard = [r for r in rules if r.work_mode is None]
    if wildcard:
        return wildcard[0]
    return None


def _rule_to_result(
    rule: CandidateAvailabilityRule, opportunity_type: OpportunityType, work_mode: WorkMode, today: date
) -> AvailabilityResult:
    if rule.available_immediately:
        return AvailabilityResult(
            opportunity_type=opportunity_type,
            work_mode=work_mode,
            available=True,
            availability_date=None,
            reason=rule.notes or "Available immediately.",
            human_review_required=False,
            source="rule",
        )
    if rule.available_from is not None:
        is_available_now = today >= rule.available_from
        return AvailabilityResult(
            opportunity_type=opportunity_type,
            work_mode=work_mode,
            available=is_available_now,
            availability_date=rule.available_from,
            reason=rule.notes
            or (
                f"Available from {rule.available_from.isoformat()}."
                if not is_available_now
                else f"Available from {rule.available_from.isoformat()} (now reached)."
            ),
            human_review_required=False,
            source="rule",
        )
    # A rule row exists but specifies neither immediate availability nor a
    # start date - incomplete data, never guessed at.
    return AvailabilityResult(
        opportunity_type=opportunity_type,
        work_mode=work_mode,
        available=False,
        availability_date=None,
        reason="An availability rule exists for this opportunity type/work mode but has no "
        "availability date or immediate-availability flag set.",
        human_review_required=True,
        source="rule",
    )


class CandidateAvailabilityService:
    async def is_available(
        self,
        db: AsyncSession,
        opportunity_type: OpportunityType,
        work_mode: WorkMode = WorkMode.UNSPECIFIED,
        today: date | None = None,
    ) -> AvailabilityResult:
        today = today or date.today()
        rules = await availability_rule_repository.list_for_opportunity(db, opportunity_type)
        rule = _pick_rule(rules, work_mode)
        if rule is not None:
            return _rule_to_result(rule, opportunity_type, work_mode, today)

        # No structured rule for this exact (opportunity_type, work_mode) -
        # fall back to the Phase 5.5 single-value profile fields rather
        # than inventing anything. This keeps older, simpler candidate
        # data usable until the candidate adds a more specific rule.
        profile = await profile_repository.get_first_profile(db)
        if profile is not None:
            if profile.immediate_joiner:
                return AvailabilityResult(
                    opportunity_type=opportunity_type,
                    work_mode=work_mode,
                    available=True,
                    availability_date=None,
                    reason="Available immediately (candidate profile default).",
                    human_review_required=False,
                    source="profile_fallback",
                )
            if profile.earliest_joining_date is not None:
                is_available_now = today >= profile.earliest_joining_date
                return AvailabilityResult(
                    opportunity_type=opportunity_type,
                    work_mode=work_mode,
                    available=is_available_now,
                    availability_date=profile.earliest_joining_date,
                    reason=f"Available from {profile.earliest_joining_date.isoformat()} "
                    "(candidate profile default).",
                    human_review_required=False,
                    source="profile_fallback",
                )

        return AvailabilityResult(
            opportunity_type=opportunity_type,
            work_mode=work_mode,
            available=False,
            availability_date=None,
            reason=f"No structured availability is configured for {opportunity_type.value}/"
            f"{work_mode.value}. Add an availability rule before sending this outreach.",
            human_review_required=True,
            source="unresolved",
        )

    async def snapshot(self, db: AsyncSession) -> list[AvailabilityResult]:
        """One evaluated result per existing rule - powers the /outreach
        Availability dashboard section. A wildcard rule (work_mode=None)
        is reported using WorkMode.UNSPECIFIED since that's the work mode
        it will actually be applied for by is_available()."""
        rules = await availability_rule_repository.list_all(db)
        today = date.today()
        return [
            _rule_to_result(rule, rule.opportunity_type, rule.work_mode or WorkMode.UNSPECIFIED, today)
            for rule in rules
        ]
