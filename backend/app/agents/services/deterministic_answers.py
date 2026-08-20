"""Database-first deterministic answers - tried before ever considering
Ollama, per the Candidate Knowledge Base priority order (database/profile,
then resume/structured records, then Answer Bank, then job context, then
Ollama last). Every function here is a pure lookup: no network calls, no
LLM. A missing field returns None (meaning: try the next priority tier),
never an invented value.

Recognizes semantic variations at the *category* level (question_classifier
maps "university"/"college"/"institution" to the same EDUCATION category)
and then, within a category, checks a handful of sub-keywords to decide
*which* stored field the question is actually asking for - without
converting between grading systems (cgpa/gpa/percentage are three
distinct fields, only the one the candidate actually filled in is ever
returned).
"""
from app.agents.schemas.question_answer import AnswerSource, QuestionCategory
from app.agents.services.candidate_context import CandidateContext


def _latest_education(context: CandidateContext):
    if not context.education:
        return None
    return max(context.education, key=lambda e: e.graduation_year or 0)


def _latest_school(context: CandidateContext):
    if not context.school_education:
        return None
    return max(context.school_education, key=lambda s: s.passing_year or 0)


def _full_name(profile) -> str | None:
    parts = [profile.first_name, profile.middle_name, profile.last_name]
    full = " ".join(p for p in parts if p)
    return full or None


def try_deterministic_answer(
    question: str, category: QuestionCategory, context: CandidateContext
) -> tuple[str, AnswerSource] | None:
    """Returns (answer, source) if this question can be answered directly
    from structured data, else None (meaning: try the next priority tier)."""
    text = question.lower()
    profile = context.profile

    if category == QuestionCategory.PERSONAL_INFORMATION:
        if "email" in text and profile.email:
            return profile.email, AnswerSource.PROFILE
        if ("phone" in text or "mobile" in text) and profile.phone:
            return profile.phone, AnswerSource.PROFILE
        if "preferred name" in text and profile.preferred_name:
            return profile.preferred_name, AnswerSource.PROFILE
        if "middle name" in text:
            return (profile.middle_name, AnswerSource.PROFILE) if profile.middle_name else None
        if "first name" in text:
            return (profile.first_name, AnswerSource.PROFILE) if profile.first_name else None
        if "last name" in text:
            return (profile.last_name, AnswerSource.PROFILE) if profile.last_name else None
        if "full name" in text or ("your name" in text and "company" not in text):
            name = _full_name(profile)
            return (name, AnswerSource.PROFILE) if name else None
        return None

    if category == QuestionCategory.LINKS or category == QuestionCategory.RESUME_DOCUMENTS:
        if "github" in text and profile.github:
            return profile.github, AnswerSource.PROFILE
        if "linkedin" in text and profile.linkedin:
            return profile.linkedin, AnswerSource.PROFILE
        if ("portfolio" in text or "website" in text) and profile.portfolio:
            return profile.portfolio, AnswerSource.PROFILE
        if "leetcode" in text and profile.leetcode:
            return profile.leetcode, AnswerSource.PROFILE
        if "hackerrank" in text and profile.hackerrank:
            return profile.hackerrank, AnswerSource.PROFILE
        if "kaggle" in text and profile.kaggle:
            return profile.kaggle, AnswerSource.PROFILE
        return None

    if category == QuestionCategory.ADDRESS_LOCATION:
        if "permanent address" in text and profile.permanent_address:
            return profile.permanent_address, AnswerSource.PROFILE
        if "city" in text and profile.city:
            return profile.city, AnswerSource.PROFILE
        if "state" in text and profile.state:
            return profile.state, AnswerSource.PROFILE
        if "country" in text and profile.country:
            return profile.country, AnswerSource.PROFILE
        if ("pin" in text or "zip" in text or "postal" in text) and profile.postal_code:
            return profile.postal_code, AnswerSource.PROFILE
        if profile.location:
            return profile.location, AnswerSource.PROFILE
        return None

    if category == QuestionCategory.SCHOOL_EDUCATION:
        latest = _latest_school(context)
        if latest is None:
            return None
        if "percentage" in text and latest.percentage is not None:
            return str(latest.percentage), AnswerSource.EDUCATION
        if "cgpa" in text and latest.cgpa is not None:
            return str(latest.cgpa), AnswerSource.EDUCATION
        if "board" in text and latest.board:
            return latest.board, AnswerSource.EDUCATION
        if "school" in text and latest.school:
            return latest.school, AnswerSource.EDUCATION
        if "year" in text and latest.passing_year:
            return str(latest.passing_year), AnswerSource.EDUCATION
        return None

    if category == QuestionCategory.EDUCATION:
        latest = _latest_education(context)
        if latest is None:
            return None
        if "graduation year" in text or ("graduat" in text and "date" not in text):
            return (str(latest.graduation_year), AnswerSource.EDUCATION) if latest.graduation_year else None
        if "cgpa" in text or "cpi" in text:
            return (str(latest.cgpa), AnswerSource.EDUCATION) if latest.cgpa is not None else None
        if "gpa" in text:
            return (str(latest.gpa), AnswerSource.EDUCATION) if latest.gpa is not None else None
        if "percentage" in text:
            return (str(latest.percentage), AnswerSource.EDUCATION) if latest.percentage is not None else None
        if "degree" in text:
            return (latest.degree, AnswerSource.EDUCATION) if latest.degree else None
        if "university" in text or "college" in text or "institution" in text:
            return latest.institution, AnswerSource.EDUCATION
        if "major" in text or "specialization" in text or "branch" in text or "field of study" in text:
            return (latest.specialization, AnswerSource.EDUCATION) if latest.specialization else None
        return None

    if category == QuestionCategory.TECHNICAL_SKILLS or category == QuestionCategory.AI_ML:
        if context.skills:
            return ", ".join(s.name for s in context.skills), AnswerSource.SKILLS
        return None

    if category == QuestionCategory.LANGUAGES:
        if context.languages:
            return (
                ", ".join(
                    f"{lang.language} ({lang.proficiency})" if lang.proficiency else lang.language
                    for lang in context.languages
                ),
                AnswerSource.PROFILE,
            )
        return None

    if category == QuestionCategory.WORK_AUTHORIZATION:
        return (profile.work_authorization, AnswerSource.PROFILE) if profile.work_authorization else None

    if category == QuestionCategory.AVAILABILITY:
        if "joining date" in text or "start" in text:
            if profile.earliest_joining_date:
                return str(profile.earliest_joining_date), AnswerSource.PROFILE
        if profile.availability:
            return profile.availability, AnswerSource.PROFILE
        return None

    if category == QuestionCategory.NOTICE_PERIOD:
        if profile.notice_period:
            return profile.notice_period, AnswerSource.PROFILE
        # Availability is the closest fallback fact if notice period specifically wasn't set.
        return (profile.availability, AnswerSource.PROFILE) if profile.availability else None

    if category == QuestionCategory.RELOCATION:
        return (
            (profile.relocation_preference, AnswerSource.PROFILE)
            if profile.relocation_preference
            else None
        )

    if category == QuestionCategory.SALARY:
        if "stipend" in text and profile.expected_stipend:
            return profile.expected_stipend, AnswerSource.PROFILE
        if "current" in text and profile.current_compensation:
            return profile.current_compensation, AnswerSource.PROFILE
        if profile.expected_salary:
            return profile.expected_salary, AnswerSource.PROFILE
        return None

    if category == QuestionCategory.CAREER_GOALS:
        if "long-term" in text or "5 years" in text or "long term" in text:
            return (profile.long_term_goal, AnswerSource.PROFILE) if profile.long_term_goal else None
        if "short-term" in text or "1 year" in text or "short term" in text:
            return (profile.short_term_goal, AnswerSource.PROFILE) if profile.short_term_goal else None
        return None

    if category == QuestionCategory.CERTIFICATIONS:
        if context.certifications:
            return ", ".join(c.name for c in context.certifications), AnswerSource.PROFILE
        return None

    if category == QuestionCategory.ACHIEVEMENTS:
        if context.achievements:
            parts = []
            for a in context.achievements:
                piece = a.title
                if a.organization:
                    piece += f" ({a.organization})"
                if a.metrics:
                    piece += f" - {a.metrics}"
                parts.append(piece)
            return "; ".join(parts), AnswerSource.PROFILE
        return None

    return None
