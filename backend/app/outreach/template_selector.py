"""OutreachTemplateSelector - picks one EmailTemplate for a draft.

Only templates whose outreach_type matches are ever considered (a
FOLLOW_UP template is never used for a JOB_APPLICATION email, etc. - see
Phase 6D spec section 27). Among those, the most specific
opportunity_type/work_mode match wins; ties are broken by is_default; a
genuine tie beyond that is reported as ambiguous rather than picked
automatically - see the spec's "Do NOT automatically choose an unrelated
template" / "Human selection if ambiguous".
"""
import uuid
from dataclasses import dataclass

from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.models.email_template import EmailTemplate, OutreachType


@dataclass
class SelectionResult:
    template: EmailTemplate | None
    ambiguous: bool
    candidates: list[EmailTemplate]
    reason: str | None


def _specificity_tier(template: EmailTemplate, opportunity_type: OpportunityType, work_mode: WorkMode) -> int | None:
    opportunity_exact = template.opportunity_type == opportunity_type
    opportunity_wild = template.opportunity_type is None
    work_mode_exact = template.work_mode == work_mode
    work_mode_wild = template.work_mode is None

    if opportunity_exact and work_mode_exact:
        return 0
    if opportunity_exact and work_mode_wild:
        return 1
    if opportunity_wild and work_mode_exact:
        return 2
    if opportunity_wild and work_mode_wild:
        return 3
    # Wrong opportunity_type and wrong work_mode entirely - never a
    # candidate, regardless of outreach_type match.
    return None


class OutreachTemplateSelector:
    def select(
        self,
        templates: list[EmailTemplate],
        outreach_type: OutreachType,
        opportunity_type: OpportunityType,
        work_mode: WorkMode,
        explicit_template_id: uuid.UUID | None = None,
    ) -> SelectionResult:
        if explicit_template_id is not None:
            match = next((t for t in templates if t.id == explicit_template_id), None)
            if match is None:
                return SelectionResult(
                    template=None,
                    ambiguous=False,
                    candidates=[],
                    reason=f"Selected template {explicit_template_id} was not found.",
                )
            if not match.is_active:
                return SelectionResult(
                    template=None,
                    ambiguous=False,
                    candidates=[],
                    reason=f"Selected template '{match.name}' is not active.",
                )
            return SelectionResult(template=match, ambiguous=False, candidates=[match], reason=None)

        active_of_type = [t for t in templates if t.is_active and t.outreach_type == outreach_type]
        if not active_of_type:
            return SelectionResult(
                template=None,
                ambiguous=False,
                candidates=[],
                reason=f"No active template exists for outreach type '{outreach_type.value}'.",
            )

        scored = [
            (tier, t)
            for t in active_of_type
            if (tier := _specificity_tier(t, opportunity_type, work_mode)) is not None
        ]
        if not scored:
            return SelectionResult(
                template=None,
                ambiguous=False,
                candidates=[],
                reason=f"No template matches opportunity type '{opportunity_type.value}' / "
                f"work mode '{work_mode.value}' for outreach type '{outreach_type.value}'.",
            )

        best_tier = min(tier for tier, _ in scored)
        best = [t for tier, t in scored if tier == best_tier]
        if len(best) == 1:
            return SelectionResult(template=best[0], ambiguous=False, candidates=best, reason=None)

        defaults = [t for t in best if t.is_default]
        if len(defaults) == 1:
            return SelectionResult(template=defaults[0], ambiguous=False, candidates=best, reason=None)

        return SelectionResult(
            template=None,
            ambiguous=True,
            candidates=best,
            reason="Multiple templates match equally well - select one explicitly.",
        )
