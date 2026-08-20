"""CandidateContextService - Phase 7B.

Turns the existing, already-trusted Candidate Knowledge Base into a
read-only, source-traceable context for deterministic technology/boolean
evidence lookups, conflict detection between structured data and resume
text, availability summaries, and a safe debug view.

This module NEVER writes to the database and NEVER duplicates candidate
data into a second store - it only composes existing loaders/services
(context_loader.load_candidate_context, resume_service,
CandidateAvailabilityService). Every method here either takes an
already-loaded CandidateContext (built once per request the normal way)
or reads the same Knowledge Base tables everything else already reads.

    VERIFIED CANDIDATE DATA
            v
    STRUCTURED CANDIDATE CONTEXT   <-- this module
            v
    DETERMINISTIC RESOLUTION       <-- this module + deterministic_answers.py
            v
    EXISTING AI FALLBACK WHEN ALLOWED
            v
    HUMAN REVIEW WHEN UNSAFE/AMBIGUOUS

A wrong guess in the technology/boolean resolver below could eliminate a
candidate from consideration, so it follows the exact same philosophy as
knockout_evaluator.py: real evidence -> a confident answer; no evidence ->
"Unknown" + requires_human_review, NEVER a guessed "No", and NEVER a
silent fall-through to the AI for this specific question shape.
"""
import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.schemas.candidate_context import (
    AvailabilitySummaryItem,
    CandidateContextDebugView,
    ConflictRecord,
    ContextSourceType,
    ResumeSummaryItem,
    SourceFact,
)
from app.agents.schemas.question_answer import QuestionCategory
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.context_loader import load_candidate_context
from app.models.resume import Resume
from app.outreach.availability_service import CandidateAvailabilityService
from app.services import resume_service

# Resume role-focus signals (Phase 7B section 14) - CONTEXTUAL SIGNALS
# ONLY. Never used to override ResumeMatcher's actual job-description-
# driven scoring (JobProcessor._select_resume is untouched); exposed
# purely for explanation/debugging/outreach personalization. Keyed on the
# exact display_name each of the four real resumes was given on import
# (Phase 7A.3) - a resume whose display_name doesn't match any key here
# simply gets no listed focus (never guessed).
RESUME_ROLE_FOCUS: dict[str, list[str]] = {
    "AI/ML Engineer Resume": [
        "AI Engineer", "AI/ML Engineer", "ML Engineer", "GenAI Engineer", "LLM Engineer",
    ],
    "Data Engineer / ML Engineer Resume": [
        "Data Engineer", "Data Scientist", "ML Engineer", "Applied ML",
    ],
    "Full Stack Developer Resume": [
        "Full Stack Engineer", "Full Stack Developer", "Web Developer", "React/Next.js roles",
    ],
    "Software Engineer Resume": [
        "Software Engineer", "SDE", "Backend Engineer", "Python Developer",
    ],
}


def resume_role_focus(resume: Resume) -> list[str]:
    """Contextual role-focus signal for a resume - see RESUME_ROLE_FOCUS
    above. Never used inside resume-selection scoring itself."""
    return RESUME_ROLE_FOCUS.get(resume.display_name, [])


# Question *shapes* (independent of question_classifier's topic category,
# same design as knockout_evaluator.is_knockout_question) that ask whether
# the candidate has experience with a specific, named technology.
_TECH_EXPERIENCE_PATTERNS = (
    "do you have experience with",
    "do you have experience in",
    "have you used",
    "have you worked with",
    "are you familiar with",
    "do you have knowledge of",
    "have you built",
    "have you developed",
)

# "How many years of X experience do you have?" - Phase 7B section 9 is
# explicit that this must NEVER be calculated from project/experience
# dates, so this shape always routes straight to human review rather than
# ever reaching the AI (which might otherwise attempt to estimate a
# number).
_YEARS_OF_EXPERIENCE_RE = re.compile(r"how many years.{0,40}experience|years of .{0,40}experience")

# Categories where the AI-grounding context should be minimized to just
# the technical/evidence-bearing sections (Phase 7B sections 17-18) -
# open-ended categories (motivation, behavioral, company-specific, ...)
# keep the existing full-context behavior unchanged, since those
# genuinely benefit from broader grounding.
_MINIMIZED_CATEGORIES = {
    QuestionCategory.TECHNICAL_SKILLS,
    QuestionCategory.AI_ML,
    QuestionCategory.CODING_DSA,
    QuestionCategory.PROJECTS,
    QuestionCategory.EXPERIENCE,
    QuestionCategory.INTERNSHIP,
}

_PHONE_RE = re.compile(r"(?:\+?\d[\d\-\s]{7,}\d)")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _normalize_phone(value: str) -> str:
    return re.sub(r"\D", "", value)


class CandidateContextService:
    """Read-only. Never modifies candidate_profiles, resumes, answer_bank,
    availability rules, projects, or skills - see the class-level
    guarantee enforced by every method below: none of them call
    db.add/db.commit/db.delete."""

    def __init__(self, availability_service: CandidateAvailabilityService | None = None):
        self._availability_service = availability_service or CandidateAvailabilityService()

    async def build_context(
        self, db: AsyncSession, resume: Resume | None = None
    ) -> CandidateContext:
        """Thin, explicit delegation to the existing loader - no duplicate
        assembly logic, per the Phase 7B "smallest clean abstraction" and
        "do not duplicate database data" requirements."""
        return await load_candidate_context(db, resume)

    async def get_availability_summary(self, db: AsyncSession) -> list[AvailabilitySummaryItem]:
        """Reuses CandidateAvailabilityService.snapshot() - never a second
        availability engine, never a hardcoded date."""
        results = await self._availability_service.snapshot(db)
        return [
            AvailabilitySummaryItem(
                opportunity_type=r.opportunity_type.value,
                work_mode=r.work_mode.value,
                available=r.available,
                availability_date=r.availability_date,
                reason=r.reason,
                human_review_required=r.human_review_required,
                source=r.source,
            )
            for r in results
        ]

    # ------------------------------------------------------------------
    # Technology/skill evidence (Phase 7B sections 8, 9, 15, 16)
    # ------------------------------------------------------------------

    def find_technology_evidence(
        self, context: CandidateContext, technology: str
    ) -> list[SourceFact]:
        """Searches verified Skills + Experience + Projects + Certifications
        (never resume free text - see the module docstring in
        candidate_context_service for why resume text is used only for
        grounding/conflict-detection, not as a primary answer source) for
        real evidence of `technology`. Deterministic and auditable, same
        pattern as resume_matcher.match_skills."""
        pattern = re.compile(r"\b" + re.escape(technology.lower()) + r"\b")
        evidence: list[SourceFact] = []

        for skill in context.skills:
            if pattern.search(skill.name.lower()):
                evidence.append(
                    SourceFact(
                        field="skills",
                        value=skill.name,
                        source=ContextSourceType.SKILL,
                        source_id=str(skill.id),
                    )
                )

        for exp in context.experience:
            haystack = " ".join(filter(None, [exp.title, exp.company, exp.description])).lower()
            if pattern.search(haystack):
                evidence.append(
                    SourceFact(
                        field="experience",
                        value=f"{exp.title or 'Role'} at {exp.company}",
                        source=ContextSourceType.EXPERIENCE,
                        source_id=str(exp.id),
                    )
                )

        for proj in context.projects:
            tech_hit = any(pattern.search(t.lower()) for t in proj.technologies)
            text_hit = any(
                field_value and pattern.search(field_value.lower())
                for field_value in (proj.description, proj.responsibilities, proj.architecture)
            )
            if tech_hit or text_hit:
                evidence.append(
                    SourceFact(
                        field="projects",
                        value=proj.name,
                        source=ContextSourceType.PROJECT,
                        source_id=str(proj.id),
                    )
                )

        for cert in context.certifications:
            if pattern.search(cert.name.lower()):
                evidence.append(
                    SourceFact(
                        field="certifications",
                        value=cert.name,
                        source=ContextSourceType.CERTIFICATION,
                        source_id=str(cert.id),
                    )
                )

        return evidence

    # Words that typically follow the named technology in this question
    # shape ("...with Java for backend work?") - used only to trim the
    # unmatched-fallback phrase below to something closer to the actual
    # technology name; never used to decide evidence.
    _TRAILING_MARKERS = (" for ", " in ", " to ", " on ", " during ", " while ", " and ")

    def _extract_technology_terms(self, question: str, context: CandidateContext) -> list[str] | None:
        """Extracts the technology name(s) actually named in the question.
        Prefers a term that genuinely exists in the candidate's own
        Skills/Projects data (so evidence lookup is exact); if the named
        technology isn't recognized at all, still returns it (trimmed) as
        an unverified term rather than silently giving up - Phase 7B
        section 8 is explicit that a technology NOT on file must route to
        human review, never fall through to the AI as if the question
        shape weren't recognized. Returns None only when this question
        doesn't match the "technology experience" shape at all."""
        text = question.lower()
        matched_start = None
        for pattern in _TECH_EXPERIENCE_PATTERNS:
            idx = text.find(pattern)
            if idx != -1:
                candidate_start = idx + len(pattern)
                if matched_start is None or candidate_start < matched_start:
                    matched_start = candidate_start
        if matched_start is None:
            return None

        remainder = re.sub(r"[?.!]+$", "", text[matched_start:]).strip()
        if not remainder:
            return None

        known_terms = {s.name for s in context.skills}
        for proj in context.projects:
            known_terms.update(proj.technologies)

        matches = [
            term
            for term in known_terms
            if re.search(r"\b" + re.escape(term.lower()) + r"\b", remainder)
        ]
        # Prefer the longest (most specific) match when one matched term is
        # a substring of another (e.g. "React" vs "React Native") so we
        # don't double-count the same mention as two separate technologies.
        matches.sort(key=len, reverse=True)
        distinct: list[str] = []
        for term in matches:
            if not any(term.lower() in longer.lower() and term != longer for longer in distinct):
                distinct.append(term)
        if distinct:
            return distinct

        cleaned = remainder
        for marker in self._TRAILING_MARKERS:
            idx = cleaned.find(marker)
            if idx != -1:
                cleaned = cleaned[:idx]
        cleaned = cleaned.strip()
        return [cleaned] if cleaned else None

    def resolve_technology_question(
        self, question: str, context: CandidateContext
    ) -> tuple[str, bool, str, list[SourceFact]] | None:
        """Deterministic boolean resolution for "do you have experience
        with X" - style questions. Returns (answer, requires_human_review,
        reason, evidence), or None when the question doesn't match this
        shape at all (caller falls through to the normal pipeline).

        NEVER infers a "No" from missing data (Phase 7B section 5/8) and
        NEVER falls through to the AI once this shape is recognized (same
        philosophy as knockout_evaluator - a wrong guess here could
        eliminate a candidate)."""
        text = question.lower()

        if _YEARS_OF_EXPERIENCE_RE.search(text):
            return (
                "Unknown",
                True,
                "No verified duration of experience is stored for any specific "
                "technology - years of experience are never calculated from "
                "project or employment dates.",
                [],
            )

        if not any(p in text for p in _TECH_EXPERIENCE_PATTERNS):
            return None

        technologies = self._extract_technology_terms(question, context)
        if technologies is None:
            return None

        all_evidence: list[SourceFact] = []
        missing: list[str] = []
        for tech in technologies:
            evidence = self.find_technology_evidence(context, tech)
            if evidence:
                all_evidence.extend(evidence)
            else:
                missing.append(tech)

        if missing:
            reason = (
                f"No verified evidence of {', '.join(missing)} in the candidate's "
                "skills, experience, or projects."
            )
            return "Unknown", True, reason, all_evidence

        source_names = sorted({e.value for e in all_evidence})
        reason = f"Verified from: {', '.join(source_names)}."
        return "Yes", False, reason, all_evidence

    # ------------------------------------------------------------------
    # Conflict detection (Phase 7B section 6)
    # ------------------------------------------------------------------

    async def detect_conflicts(
        self, db: AsyncSession, context: CandidateContext
    ) -> list[ConflictRecord]:
        """Compares structured profile facts against every resume's
        extracted text. Never auto-overwrites structured data - only
        reports a conflict, with a deterministic, explainable resolution
        (structured Candidate Knowledge Base data always outranks resume
        text - see the Phase 7B source-priority order). Read-only: loads
        every resume but changes nothing."""
        conflicts: list[ConflictRecord] = []
        profile = context.profile
        resumes = await resume_service.list_resumes(db)

        for resume in resumes:
            if not resume.extracted_text:
                continue
            text = resume.extracted_text

            if profile.phone:
                found_phones = _PHONE_RE.findall(text)
                normalized_profile_phone = _normalize_phone(profile.phone)
                conflicting_phone = None
                for found in found_phones:
                    normalized_found = _normalize_phone(found)
                    if len(normalized_found) < 8:
                        continue
                    # A resume phone that simply contains (or is contained
                    # by) the stored number - e.g. with/without a country
                    # code - is the SAME fact, not a conflict.
                    if normalized_found in normalized_profile_phone or normalized_profile_phone in normalized_found:
                        conflicting_phone = None
                        break
                    if conflicting_phone is None:
                        conflicting_phone = found
                if conflicting_phone:
                    conflicts.append(
                        ConflictRecord(
                            field="phone",
                            source_a="candidate_profile",
                            value_a=profile.phone,
                            source_b=f"resume:{resume.display_name}",
                            value_b=conflicting_phone,
                            reason="Structured profile phone does not match a phone number found in this resume.",
                            resolved_value=profile.phone,
                            resolution="candidate_profile (structured Knowledge Base) outranks resume text.",
                        )
                    )

            if profile.email:
                found_emails = {m.lower() for m in _EMAIL_RE.findall(text)}
                if found_emails and profile.email.lower() not in found_emails:
                    conflicts.append(
                        ConflictRecord(
                            field="email",
                            source_a="candidate_profile",
                            value_a=profile.email,
                            source_b=f"resume:{resume.display_name}",
                            value_b=sorted(found_emails)[0],
                            reason="Structured profile email does not match the email found in this resume.",
                            resolved_value=profile.email,
                            resolution="candidate_profile (structured Knowledge Base) outranks resume text.",
                        )
                    )

        return conflicts

    # ------------------------------------------------------------------
    # AI context minimization (Phase 7B sections 17-18)
    # ------------------------------------------------------------------

    def build_context_text_for_category(
        self, context: CandidateContext, category: QuestionCategory
    ) -> str:
        """For technical/evidence categories, returns a minimized prompt
        text (name + experience + projects + skills only) instead of the
        full context - so a question like "Do you have experience with
        FastAPI?" never sends DOB/address/phone/salary/work-authorization
        to the AI. Every other category keeps the existing, full
        context.as_prompt_text() behavior unchanged (open-ended categories
        like motivation/behavioral genuinely benefit from full grounding).

        Note: as_prompt_text() itself never includes DOB, address, phone,
        email, salary, or work authorization for ANY category - see its
        source - so this narrows further only for the technical
        categories, on top of that existing baseline guarantee."""
        if category not in _MINIMIZED_CATEGORIES:
            return context.as_prompt_text()

        lines: list[str] = []
        name = " ".join(filter(None, [context.profile.first_name, context.profile.last_name]))
        if name:
            lines.append(f"Name: {name}")

        for exp in context.experience:
            header = f"Experience ({exp.experience_type.value}): {exp.title or 'Role'} at {exp.company}"
            if exp.start_date:
                header += f" ({exp.start_date} - {exp.end_date or 'Present'})"
            lines.append(header)
            if exp.description:
                lines.append(f"  - {exp.description}")

        for proj in context.projects:
            header = f"Project: {proj.name}"
            if proj.technologies:
                header += f" [{', '.join(proj.technologies)}]"
            lines.append(header)
            if proj.description:
                lines.append(f"  - {proj.description}")

        if context.skills:
            lines.append("Skills: " + ", ".join(s.name for s in context.skills))

        return "\n".join(lines) if lines else "No candidate technical information available."

    # ------------------------------------------------------------------
    # Safe debug view (Phase 7B section 21)
    # ------------------------------------------------------------------

    def build_debug_view(
        self,
        context: CandidateContext,
        resumes: list[Resume],
        availability: list[AvailabilitySummaryItem],
        conflicts: list[ConflictRecord],
    ) -> CandidateContextDebugView:
        profile = context.profile
        name = " ".join(filter(None, [profile.first_name, profile.last_name])) or None

        employment_types = sorted({item.opportunity_type for item in availability})

        if profile.remote_preference == "flexible":
            accepted_work_modes = ["remote", "hybrid", "onsite"]
        elif profile.remote_preference:
            accepted_work_modes = [profile.remote_preference]
        else:
            accepted_work_modes = []

        resume_items = [
            ResumeSummaryItem(
                id=r.id,
                original_filename=r.original_filename,
                display_name=r.display_name,
                role_focus=resume_role_focus(r),
                extraction_status=r.extraction_status.value,
            )
            for r in resumes
        ]

        return CandidateContextDebugView(
            has_data=context.has_any_data(),
            name=name,
            preferred_roles=list(profile.preferred_roles or []),
            preferred_locations=list(profile.preferred_locations or []),
            employment_types=employment_types,
            accepted_work_modes=accepted_work_modes,
            education_count=len(context.education),
            experience_count=len(context.experience),
            skills_count=len(context.skills),
            projects_count=len(context.projects),
            certifications_count=len(context.certifications),
            achievements_count=len(context.achievements),
            languages_count=len(context.languages),
            resumes=resume_items,
            availability=availability,
            conflicts=conflicts,
        )
