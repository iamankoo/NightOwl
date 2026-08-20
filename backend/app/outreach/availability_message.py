"""Converts a structured AvailabilityResult into a natural-language
sentence for the {{candidate.availability}} template variable. This is the
ONLY place an availability sentence is worded - templates never contain
hardcoded availability text (see the Phase 6D spec's "IMPORTANT USER
AVAILABILITY RULE"), and this generator never invents a date or
availability state that AvailabilityResult didn't already report.
"""
from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.outreach.availability_service import AvailabilityResult

_OPPORTUNITY_LABEL: dict[OpportunityType, str] = {
    OpportunityType.INTERNSHIP: "an internship",
    OpportunityType.FULL_TIME: "a full-time role",
    OpportunityType.PART_TIME: "a part-time role",
    OpportunityType.CONTRACT: "a contract role",
    OpportunityType.RESEARCH: "a research role",
    OpportunityType.OTHER: "this opportunity",
}

_WORK_MODE_QUALIFIER: dict[WorkMode, str] = {
    WorkMode.REMOTE: "remote ",
    WorkMode.HYBRID: "hybrid ",
    WorkMode.ON_SITE: "on-site ",
    WorkMode.UNSPECIFIED: "",
}


def _qualified_opportunity(opportunity_type: OpportunityType, work_mode: WorkMode) -> str:
    label = _OPPORTUNITY_LABEL[opportunity_type]
    qualifier = _WORK_MODE_QUALIFIER[work_mode]
    if not qualifier:
        return label
    # "an internship" -> "a remote internship"; "a full-time role" -> "a
    # remote full-time role". Reuse the label's existing article.
    article, _, rest = label.partition(" ")
    return f"{article} {qualifier}{rest}"


def _format_date(value) -> str:
    return f"{value:%B} {value.day}, {value.year}"


class AvailabilityMessageGenerator:
    def generate(self, result: AvailabilityResult) -> str:
        if result.human_review_required:
            # Never fabricate a sentence when availability itself is
            # unresolved - the composer routes this to human review
            # instead of sending an empty/misleading availability claim.
            return ""

        opportunity_phrase = _qualified_opportunity(result.opportunity_type, result.work_mode)

        if result.available:
            if result.opportunity_type == OpportunityType.INTERNSHIP:
                return "I am available to start an internship immediately."
            return f"I am currently available to start {opportunity_phrase} immediately."

        if result.availability_date is not None:
            return (
                f"I would be available to join {opportunity_phrase} "
                f"from {_format_date(result.availability_date)}."
            )

        # available=False with no date is only reachable via an
        # incomplete rule (see availability_service._rule_to_result) -
        # already surfaced as human_review_required in that case, so this
        # branch is unreachable in practice but kept as a safe fallback.
        return ""
