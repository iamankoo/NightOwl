"""Deterministic evaluation of knockout (eligibility-gate) questions -
"Are you willing to relocate?", "Are you legally authorized to work?",
"Do you have the required experience?", etc.

These get a special path because a wrong guess here can eliminate a
candidate from consideration entirely. Ollama is NEVER used to produce a
knockout YES/NO - every answer here is either read directly from the
database, or explicitly "unknown" with requires_human_review=True. There
is no LLM call anywhere in this module.

is_knockout_question() detects the question *shape* (an eligibility-gate
phrasing) independent of topic, since the same shape ("Are you willing to
X?", "Do you meet Y?", "Can you Z?") applies across relocation, work
authorization, education/experience requirements, shifts, etc. -
evaluate_knockout() then dispatches by topic.
"""
from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.services.candidate_context import CandidateContext

_KNOCKOUT_SHAPE_PATTERNS = (
    "are you willing to",
    "are you legally",
    "will you require",
    "do you require sponsorship",
    "do you meet",
    "do you have the required",
    "can you start by",
    "are you available for the required",
    "are you comfortable working",
    "are you eligible",
    "do you have any active backlogs",
    "are you willing to work",
)


def is_knockout_question(question: str) -> bool:
    text = question.lower()
    return any(pattern in text for pattern in _KNOCKOUT_SHAPE_PATTERNS)


def evaluate_knockout(
    question: str,
    context: CandidateContext,
    job_analysis: JobAnalysis | None,
) -> tuple[str, bool, str | None] | None:
    """Returns (answer, requires_human_review, reason), or None if this
    isn't a knockout topic this evaluator recognizes (caller should fall
    through to the normal resolution pipeline in that case)."""
    text = question.lower()
    profile = context.profile

    if "sponsorship" in text or "authorized to work" in text or ("legally" in text and "work" in text):
        if profile.work_authorization:
            return profile.work_authorization, False, None
        return "Unknown", True, "Work authorization status is not on file."

    if "relocat" in text:
        if profile.relocation_preference:
            label = {"yes": "Yes", "no": "No", "maybe": "Maybe"}.get(
                profile.relocation_preference, profile.relocation_preference
            )
            return label, False, None
        return "Unknown", True, "Relocation preference is not on file."

    if "work from office" in text or "work onsite" in text or "five days a week from office" in text:
        if profile.remote_preference:
            compatible = profile.remote_preference in ("onsite", "hybrid", "flexible")
            return ("Yes" if compatible else "No"), False, None
        return "Unknown", True, "Office/remote work preference is not on file."

    if "backlog" in text:
        return (
            "Unknown",
            True,
            "Backlog status is not tracked in the candidate knowledge base.",
        )

    education_requirement_question = "required degree" in text or (
        "minimum" in text and ("cgpa" in text or "gpa" in text or "educational requirement" in text)
    )
    if education_requirement_question:
        if job_analysis is None:
            return (
                "Unknown",
                True,
                "No job description was supplied to evaluate the education requirement against.",
            )
        if not job_analysis.education_requirements:
            return "Yes", False, "No specific education requirement was stated for this job."
        return (
            "Unknown",
            True,
            "Comparing stored education records against a qualitative job "
            "requirement isn't reliable enough to answer automatically.",
        )

    if "required experience" in text or ("years of experience" in text and "required" in text):
        if job_analysis is None:
            return (
                "Unknown",
                True,
                "No job description was supplied to evaluate the experience requirement against.",
            )
        return (
            "Unknown",
            True,
            "Comparing stored experience records against a qualitative job "
            "requirement isn't reliable enough to answer automatically.",
        )

    if "required duration" in text or "start by" in text or "join by" in text:
        if profile.earliest_joining_date or profile.availability:
            value = str(profile.earliest_joining_date or profile.availability)
            return value, False, None
        return "Unknown", True, "Availability/joining date is not on file."

    if "required shift" in text or "night shift" in text or "rotational" in text:
        return "Unknown", True, "Shift preference is not tracked in the candidate knowledge base."

    if "background verification" in text or "sign the required agreement" in text or "sign an nda" in text:
        return (
            "Unknown",
            True,
            "This requires explicit candidate consent and cannot be answered automatically.",
        )

    if "required technical skills" in text:
        if context.skills:
            return (
                ", ".join(s.name for s in context.skills),
                bool(job_analysis is None),
                None
                if job_analysis
                else "No job description was supplied to compare required skills against.",
            )
        return "Unknown", True, "No skills are on file."

    return None
