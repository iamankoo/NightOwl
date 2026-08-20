"""Builds the {{namespace.field}} variable dict used by
app/outreach/template_renderer.py. Every value here comes from either the
candidate's structured knowledge base (via CandidateContext, the same
object QuestionAnswerer/CoverLetterGenerator already use), the resume the
composer selected, or facts the user explicitly supplied about the
recipient/company/role - never fabricated, never inferred from unrelated
fields (see the Phase 6D spec's "no fabricated facts" rule).

Only a bounded, relevant excerpt of skills/projects/experience/education
is exposed (section 28: "do not include the entire resume") - full detail
lives in the resume attachment, not the email body.
"""
from dataclasses import dataclass

from app.agents.services.candidate_context import CandidateContext
from app.models.candidate_availability_rule import OpportunityType, WorkMode
from app.models.resume import Resume

_MAX_SKILLS = 8
_MAX_PROJECTS = 2
_MAX_EXPERIENCE = 1
_MAX_EDUCATION = 1

_WORK_MODE_LABEL: dict[WorkMode, str] = {
    WorkMode.REMOTE: "Remote",
    WorkMode.HYBRID: "Hybrid",
    WorkMode.ON_SITE: "On-site",
    WorkMode.UNSPECIFIED: "Not specified",
}

_OPPORTUNITY_LABEL: dict[OpportunityType, str] = {
    OpportunityType.INTERNSHIP: "Internship",
    OpportunityType.FULL_TIME: "Full-time",
    OpportunityType.PART_TIME: "Part-time",
    OpportunityType.CONTRACT: "Contract",
    OpportunityType.RESEARCH: "Research",
    OpportunityType.OTHER: "Other",
}


@dataclass
class RecipientInfo:
    email: str
    recruiter_first_name: str | None = None
    recruiter_full_name: str | None = None


@dataclass
class RoleInfo:
    company_name: str
    role_title: str | None = None
    role_location: str | None = None


def _candidate_name(context: CandidateContext) -> str:
    profile = context.profile
    name = " ".join(filter(None, [profile.preferred_name or profile.first_name, profile.last_name]))
    return name.strip()


def _skills_text(context: CandidateContext) -> str:
    names = [s.name for s in context.skills[:_MAX_SKILLS]]
    return ", ".join(names)


def _projects_text(context: CandidateContext) -> str:
    parts = []
    for project in context.projects[:_MAX_PROJECTS]:
        if project.description:
            parts.append(f"{project.name} ({project.description.strip().split('.')[0]})")
        else:
            parts.append(project.name)
    return "; ".join(parts)


def _experience_text(context: CandidateContext) -> str:
    parts = []
    for exp in context.experience[:_MAX_EXPERIENCE]:
        title = exp.title or exp.experience_type.value.replace("_", " ").title()
        parts.append(f"{title} at {exp.company}")
    return "; ".join(parts)


def _education_text(context: CandidateContext) -> str:
    parts = []
    for edu in context.education[:_MAX_EDUCATION]:
        segment = edu.institution
        if edu.degree:
            segment = f"{edu.degree}, {segment}"
        parts.append(segment)
    return "; ".join(parts)


def build_variables(
    context: CandidateContext,
    recipient: RecipientInfo,
    role: RoleInfo,
    opportunity_type: OpportunityType,
    work_mode: WorkMode,
    availability_message: str,
    resume: Resume | None,
    ai_personalized_intro: str = "",
) -> dict[str, str]:
    profile = context.profile
    return {
        "candidate.name": _candidate_name(context),
        "candidate.email": profile.email or "",
        "candidate.phone": profile.phone or "",
        "candidate.github": profile.github or "",
        "candidate.linkedin": profile.linkedin or "",
        "candidate.skills": _skills_text(context),
        "candidate.projects": _projects_text(context),
        "candidate.experience": _experience_text(context),
        "candidate.education": _education_text(context),
        "candidate.availability": availability_message,
        "company.name": role.company_name,
        "role.title": role.role_title or "",
        "role.location": role.role_location or "",
        "role.work_mode": _WORK_MODE_LABEL[work_mode],
        "role.opportunity_type": _OPPORTUNITY_LABEL[opportunity_type],
        "resume.name": resume.display_name if resume else "",
        # Never a fabricated name - "there" is the documented safe
        # fallback greeting (Phase 6D spec section 6).
        "recruiter.first_name": recipient.recruiter_first_name or "there",
        "recruiter.full_name": recipient.recruiter_full_name or "",
        "ai.personalized_intro": ai_personalized_intro,
    }
