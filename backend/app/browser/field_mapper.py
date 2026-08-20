"""Maps detected browser FormFields to NightOwl's existing Candidate
Knowledge Base.

Two tiers, deliberately in this priority order (never reversed):

1. Direct structural mapping - well-known field shapes (name, email,
   phone, links, university, graduation year, CGPA, skills, resume)
   resolved straight from the already-loaded CandidateContext. Zero
   Ollama calls.
2. Everything else (free-text/textarea questions, and any select/radio
   this module cannot confidently resolve on its own) is handed to the
   EXISTING Phase 4 QuestionAnswerer - this module never reimplements
   that reasoning/knockout/answer-bank pipeline.

Nothing here ever guesses: a field this module can't resolve with an
exact, unambiguous signal is marked requires_human_review instead.
"""
import re
import uuid
from collections.abc import Callable
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.schemas.question_answer import AnswerLength
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.question_answerer import QuestionAnswerer
from app.browser.date_calculator import (
    AvailabilitySettings,
    calculate_availability_date,
    format_for_input,
)
from app.browser.models import CheckboxIntent, ElementType, FilePurpose, FormField

# Order matters: more specific patterns are listed first so e.g. "last
# name" doesn't get caught by a broader "name" pattern (there is no bare
# "name" pattern at all, precisely because it's too ambiguous - it could
# mean first, last, full, company, or project name).
_DIRECT_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"first\s*name", re.IGNORECASE), "first_name"),
    (re.compile(r"last\s*name|surname|family\s*name", re.IGNORECASE), "last_name"),
    (re.compile(r"middle\s*name", re.IGNORECASE), "middle_name"),
    (re.compile(r"preferred\s*name|nick\s*name", re.IGNORECASE), "preferred_name"),
    (re.compile(r"e-?mail", re.IGNORECASE), "email"),
    (re.compile(r"phone|mobile|contact\s*number", re.IGNORECASE), "phone"),
    (re.compile(r"linkedin", re.IGNORECASE), "linkedin"),
    (re.compile(r"github", re.IGNORECASE), "github"),
    (re.compile(r"leetcode", re.IGNORECASE), "leetcode"),
    (re.compile(r"hackerrank", re.IGNORECASE), "hackerrank"),
    (re.compile(r"kaggle", re.IGNORECASE), "kaggle"),
    (re.compile(r"portfolio|personal\s*website", re.IGNORECASE), "portfolio"),
    (re.compile(r"postal\s*code|zip\s*code|pin\s*?code", re.IGNORECASE), "postal_code"),
    (re.compile(r"city\b", re.IGNORECASE), "city"),
    (re.compile(r"state\b|province", re.IGNORECASE), "state"),
    (re.compile(r"country\b", re.IGNORECASE), "country"),
    (re.compile(r"current\s*address|address\b", re.IGNORECASE), "address"),
    (re.compile(r"location\b", re.IGNORECASE), "location"),
    (re.compile(r"university|college|institution", re.IGNORECASE), "education.institution"),
    (
        re.compile(r"graduation\s*year|year\s*of\s*graduation|passing\s*year", re.IGNORECASE),
        "education.graduation_year",
    ),
    (re.compile(r"\bcgpa\b", re.IGNORECASE), "education.cgpa"),
    (re.compile(r"\bgpa\b", re.IGNORECASE), "education.gpa"),
    (re.compile(r"percentage", re.IGNORECASE), "education.percentage"),
    (re.compile(r"degree\b|qualification", re.IGNORECASE), "education.degree"),
    (re.compile(r"skills?\b", re.IGNORECASE), "skills"),
]

_EDUCATION_TARGET = "education."

# Choice-style fields: never guess an option - exact match against
# candidate data or existing options, otherwise human review. Custom
# dropdowns/autocomplete are choice fields too, even though their actual
# open/search/select interaction happens live in FormFiller.
_CHOICE_TYPES = (ElementType.SELECT, ElementType.RADIO, ElementType.CUSTOM_DROPDOWN, ElementType.AUTOCOMPLETE)

# Legal/consent/declaration checkboxes - human review unless the exact
# (normalized) declaration text is in the user-configured allow-list.
# Deliberately narrower than "marketing" below (no overlap): these are
# about attesting/agreeing/certifying, not about opting into email.
_CONSENT_HINTS = re.compile(
    r"\bagree\b|\bconsent\b|\bterms\b|privacy\s*policy|\bcertify\b|declar|"
    r"acknowledge|accurate\s+to\s+the\s+best|\bgdpr\b|electronic\s+signature|"
    r"e-?signature|true\s+and\s+complete",
    re.IGNORECASE,
)

# Marketing/promotional checkboxes - left unchecked by default policy
# (not "human review": NightOwl confidently declines these unless the
# user has explicitly configured otherwise - see Settings.
# marketing_checkbox_opt_in, default False/decline).
_MARKETING_HINTS = re.compile(
    r"promotional|marketing|newsletter|subscribe|send\s+me\s+updates|"
    r"special\s+offers|opt.?in\s+to\s+(email|communications)",
    re.IGNORECASE,
)

# Factual boolean-preference checkboxes: only profile fields with clean
# yes/no/maybe semantics are ever auto-resolved this way - never
# work_authorization (free text, country-specific, too ambiguous to
# infer safely from a single string).
_FACTUAL_BOOLEAN_CHECKBOX_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"relocat", re.IGNORECASE), "relocation_preference"),
    (re.compile(r"remote|work\s*from\s*home", re.IGNORECASE), "remote_preference"),
]

_SKILL_EXPERIENCE_PATTERN = re.compile(r"(?:have|has)\s+(.+?)\s+experience", re.IGNORECASE)

# Only radio groups matching one of these get an automated attempt - and
# even then, only on an exact text match against the candidate's stored
# value (see _resolve_radio_group). Everything else is human review.
_RADIO_GROUP_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"relocat", re.IGNORECASE), "relocation_preference"),
    (
        re.compile(r"work\s*authoriz|visa\s*sponsor|sponsorship|eligib(le|ility)\s*to\s*work", re.IGNORECASE),
        "work_authorization",
    ),
    (re.compile(r"remote|work\s*from\s*home", re.IGNORECASE), "remote_preference"),
]

_DATE_FIELD_HINTS = re.compile(
    r"available|availability|start\s*date|starting\s*date|joining\s*date|"
    r"date\s*of\s*joining|when\s*can\s*you\s*start|expected\s*start|"
    r"notice\s*period",
    re.IGNORECASE,
)


def _field_haystack(field: FormField) -> str:
    return " ".join(filter(None, [field.label, field.aria_label, field.placeholder, field.name, field.id]))


def _normalize_declaration_text(text: str) -> str:
    return " ".join(text.strip().lower().split())


def _first_match(haystack: str) -> str | None:
    for pattern, target in _DIRECT_PATTERNS:
        if pattern.search(haystack):
            return target
    return None


def _group_radio_fields(fields: list[FormField]) -> dict[str, list[FormField]]:
    groups: dict[str, list[FormField]] = {}
    for f in fields:
        if f.element_type == ElementType.RADIO and f.name:
            groups.setdefault(f.name, []).append(f)
    return groups


class FieldMapper:
    def __init__(
        self,
        question_answerer: QuestionAnswerer,
        allowed_consent_declarations: list[str] | None = None,
        today_fn: Callable[[], date] = date.today,
    ):
        self._question_answerer = question_answerer
        # Exact-text (normalized) allow-list of consent/legal declarations
        # the user has explicitly pre-approved - empty by default, so the
        # safe default (human review) always applies until the user opts
        # a specific declaration in.
        self._allowed_consent_declarations = {
            _normalize_declaration_text(d) for d in (allowed_consent_declarations or [])
        }
        self._today = today_fn

    async def map_fields(
        self,
        db: AsyncSession,
        fields: list[FormField],
        context: CandidateContext,
        resume_id: uuid.UUID | None,
        job_description: str | None,
    ) -> list[FormField]:
        radio_groups = _group_radio_fields(fields)
        resolved_radio_ids: set[str] = set()
        for group in radio_groups.values():
            self._resolve_radio_group(group, context)
            resolved_radio_ids.update(f.field_id for f in group)

        mapped: list[FormField] = []
        for field in fields:
            if field.field_id in resolved_radio_ids:
                mapped.append(field)
                continue
            mapped.append(await self.map_field(db, field, context, resume_id, job_description))
        return mapped

    async def map_field(
        self,
        db: AsyncSession,
        field: FormField,
        context: CandidateContext,
        resume_id: uuid.UUID | None,
        job_description: str | None,
    ) -> FormField:
        if field.element_type == ElementType.FILE_INPUT:
            return self._map_file_field(field, resume_id)

        if field.element_type in (ElementType.BUTTON, ElementType.LINK, ElementType.OTHER):
            # Not data fields - FormFiller (not the mapper) decides
            # navigation/final-submission handling for these.
            return field

        if field.element_type == ElementType.CHECKBOX:
            return self._map_checkbox(field, context)

        if field.element_type in (
            ElementType.DATE_INPUT,
            ElementType.DATETIME_LOCAL_INPUT,
            ElementType.MONTH_INPUT,
            ElementType.TIME_INPUT,
        ):
            return self._resolve_date_field(field, context)

        haystack = _field_haystack(field)
        target = _first_match(haystack)

        if target is not None:
            return self._resolve_direct(field, target, context)

        if field.element_type in _CHOICE_TYPES:
            # No confident structural match for a choice field - never
            # guess an option; require human review instead.
            field.requires_human_review = True
            field.review_reason = "No confident mapping for this choice field; human review required."
            field.confidence = 0.0
            return field

        question_text = field.label or field.aria_label or field.placeholder
        if not question_text:
            field.requires_human_review = True
            field.review_reason = "Field has no identifiable label/question text."
            field.confidence = 0.0
            return field

        answer_length = AnswerLength.LONG if field.element_type == ElementType.TEXTAREA else AnswerLength.SHORT
        result = await self._question_answerer.answer(
            db,
            question_text,
            context,
            answer_length=answer_length,
            job_description=job_description,
        )
        field.question = result.question
        field.category = result.category.value
        field.source = result.source.value
        field.confidence = result.confidence
        field.requires_human_review = result.requires_human_review
        field.review_reason = result.reason
        if not result.requires_human_review and result.answer:
            field.resolved_value = result.answer
            field.mapped_candidate_field = f"question_answerer:{result.source.value}"
        return field

    def _resolve_direct(self, field: FormField, target: str, context: CandidateContext) -> FormField:
        field.mapped_candidate_field = target
        if target == "skills":
            field.source = "skills"
        elif target.startswith(_EDUCATION_TARGET):
            field.source = "education"
        else:
            field.source = "profile"

        value = self._lookup(target, context)
        if not value:
            field.requires_human_review = True
            field.review_reason = f"No {target} on file for the candidate."
            field.confidence = 0.0
            return field

        field.resolved_value = value
        field.confidence = 1.0
        field.requires_human_review = False

        if field.element_type in (ElementType.SELECT, ElementType.CUSTOM_DROPDOWN, ElementType.AUTOCOMPLETE) and field.options:
            matched = self._match_option(value, field.options)
            if matched is None:
                field.requires_human_review = True
                field.review_reason = f"Candidate value {value!r} does not match any available option."
                field.resolved_value = None
                field.confidence = 0.0
            else:
                field.resolved_value = matched
        return field

    @staticmethod
    def _lookup(target: str, context: CandidateContext) -> str | None:
        if target == "skills":
            if not context.skills:
                return None
            return ", ".join(s.name for s in context.skills)
        if target.startswith(_EDUCATION_TARGET):
            if not context.education:
                return None
            latest = context.education[0]
            value = getattr(latest, target.split(".", 1)[1], None)
            return str(value) if value is not None else None
        value = getattr(context.profile, target, None)
        return str(value) if value else None

    @staticmethod
    def _match_option(value: str, options: list[str]) -> str | None:
        lowered = value.strip().lower()
        for opt in options:
            if opt.strip().lower() == lowered:
                return opt
        return None

    def _map_checkbox(self, field: FormField, context: CandidateContext) -> FormField:
        haystack = _field_haystack(field)

        if _CONSENT_HINTS.search(haystack):
            field.checkbox_intent = CheckboxIntent.CONSENT_LEGAL
            field.category = "legal_compliance"
            declaration = _normalize_declaration_text(field.label or haystack)
            if declaration in self._allowed_consent_declarations:
                field.resolved_bool = True
                field.confidence = 1.0
                field.requires_human_review = False
                field.source = "policy"
                field.mapped_candidate_field = "allowed_consent_declarations"
                field.review_reason = "Matched an explicitly user-approved consent declaration."
            else:
                field.requires_human_review = True
                field.review_reason = (
                    "Consent/terms/legal declaration checkboxes require human review unless "
                    "explicitly pre-approved by the candidate."
                )
                field.confidence = 0.0
            return field

        if _MARKETING_HINTS.search(haystack):
            field.checkbox_intent = CheckboxIntent.MARKETING
            field.category = "marketing"
            field.resolved_bool = False
            field.confidence = 1.0
            field.requires_human_review = False
            field.source = "policy"
            field.review_reason = "Marketing/promotional checkboxes are left unchecked by default policy."
            return field

        for pattern, attr in _FACTUAL_BOOLEAN_CHECKBOX_PATTERNS:
            if not pattern.search(haystack):
                continue
            value = getattr(context.profile, attr, None)
            if not value:
                break  # recognized topic, but no stored preference - fall through to human review
            field.checkbox_intent = CheckboxIntent.FACTUAL
            field.mapped_candidate_field = attr
            field.source = "profile"
            field.category = "job_preferences"
            field.resolved_bool = str(value).strip().lower() == "yes"
            field.confidence = 1.0
            field.requires_human_review = False
            return field

        skill_match = _SKILL_EXPERIENCE_PATTERN.search(haystack)
        if skill_match:
            skill_name = skill_match.group(1).strip().lower()
            field.checkbox_intent = CheckboxIntent.FACTUAL
            field.category = "technical_skills"
            has_skill = any(s.name.strip().lower() == skill_name for s in context.skills)
            if has_skill:
                field.mapped_candidate_field = "skills"
                field.source = "skills"
                field.resolved_bool = True
                field.confidence = 1.0
                field.requires_human_review = False
            else:
                # Absence from the recorded skill list is not proof the
                # candidate lacks the skill - never confidently uncheck a
                # claim about their own experience; ask instead.
                field.requires_human_review = True
                field.review_reason = f"No '{skill_name}' skill on file to confirm or deny this question."
                field.confidence = 0.0
            return field

        field.checkbox_intent = CheckboxIntent.UNKNOWN
        field.requires_human_review = True
        field.review_reason = "Checkbox intent is not determinable from candidate data; human review required."
        field.confidence = 0.0
        return field

    def _resolve_date_field(self, field: FormField, context: CandidateContext) -> FormField:
        profile = context.profile
        preferred_time = getattr(profile, "preferred_start_time", None)

        if field.element_type == ElementType.TIME_INPUT:
            if not preferred_time:
                field.requires_human_review = True
                field.review_reason = "No preferred start time on file."
                field.confidence = 0.0
                return field
            field.resolved_value = preferred_time
            field.mapped_candidate_field = "preferred_start_time"
            field.source = "profile"
            field.category = "availability"
            field.confidence = 1.0
            field.requires_human_review = False
            return field

        haystack = _field_haystack(field)
        if not _DATE_FIELD_HINTS.search(haystack):
            field.requires_human_review = True
            field.review_reason = "Could not determine what date this field is asking for; human review required."
            field.confidence = 0.0
            return field

        settings = AvailabilitySettings(
            immediate_joiner=getattr(profile, "immediate_joiner", None),
            earliest_joining_date=getattr(profile, "earliest_joining_date", None),
            notice_period_days=getattr(profile, "notice_period_days", None),
            notice_period_unit=getattr(profile, "notice_period_unit", None),
            preferred_start_time=preferred_time,
        )
        computed = calculate_availability_date(settings, reference_date=self._today())
        if computed is None:
            field.requires_human_review = True
            field.review_reason = (
                "No notice period, immediate-joiner status, or explicit joining date on file "
                "to calculate an availability date."
            )
            field.confidence = 0.0
            return field

        formatted = format_for_input(
            computed, field.element_type.value, preferred_start_time=preferred_time
        )
        if formatted is None:
            field.requires_human_review = True
            field.review_reason = (
                "Calculated an availability date, but could not format it for this field "
                "(e.g. a datetime field needs a preferred start time on file too)."
            )
            field.confidence = 0.0
            return field

        field.resolved_value = formatted
        field.mapped_candidate_field = "availability_date"
        field.source = "profile"
        field.category = "availability"
        field.confidence = 1.0
        field.requires_human_review = False
        return field

    def _resolve_radio_group(self, group: list[FormField], context: CandidateContext) -> None:
        question_text = next((f.question for f in group if f.question), None)
        name_hint = group[0].name or ""
        haystack = f"{question_text or ''} {name_hint}"

        profile_attr = None
        for pattern, attr in _RADIO_GROUP_PATTERNS:
            if pattern.search(haystack):
                profile_attr = attr
                break

        if profile_attr is None:
            for f in group:
                f.requires_human_review = True
                f.review_reason = "Could not determine what this radio group is asking; human review required."
                f.confidence = 0.0
            return

        value = getattr(context.profile, profile_attr, None)
        if not value:
            for f in group:
                f.requires_human_review = True
                f.review_reason = f"No {profile_attr} on file for the candidate."
                f.confidence = 0.0
            return

        match = next(
            (f for f in group if f.label and f.label.strip().lower() == str(value).strip().lower()),
            None,
        )
        if match is None:
            for f in group:
                f.requires_human_review = True
                f.review_reason = (
                    f"Candidate value {value!r} does not exactly match any radio option; "
                    "human review required."
                )
                f.confidence = 0.0
            return

        for f in group:
            f.mapped_candidate_field = profile_attr
            f.source = "profile"
            f.category = "job_preferences"
            f.resolved_bool = f is match
            f.confidence = 1.0
            f.requires_human_review = False

    def _map_file_field(self, field: FormField, resume_id: uuid.UUID | None) -> FormField:
        if field.file_purpose == FilePurpose.RESUME:
            if resume_id is None:
                field.requires_human_review = True
                field.review_reason = "Resume upload field detected but no resume_id was supplied."
                field.confidence = 0.0
                return field
            field.mapped_candidate_field = "resume"
            field.source = "resume"
            field.resolved_value = str(resume_id)
            field.confidence = 0.9
            field.requires_human_review = False
            return field

        purpose = field.file_purpose.value if field.file_purpose else "unknown"
        field.requires_human_review = True
        field.review_reason = f"File field purpose is '{purpose}'; not auto-uploaded."
        field.confidence = 0.0
        return field
