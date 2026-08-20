"""Answers a single application-question, following the Candidate
Knowledge Base priority order end to end:

    1. Normalize + classify the question (deterministic, no LLM)
    2. Sensitive/demographic questions -> always human review
    3. Knockout (eligibility-gate) questions -> deterministic yes/no/unknown
       evaluation, NEVER Ollama (see knockout_evaluator.py)
    4. Database / candidate profile, structured knowledge base, resume
       (deterministic, no LLM)
    5. Saved Answer Bank entry (deterministic, no LLM)
    6. Contextual LLM generation, grounded in job + candidate context -
       only if there's at least some candidate data to ground it in
    7. Human review, when none of the above can produce a factual answer

Step 6 (contextual generation) is delegated to a pluggable
ContextualAnswerProvider (see app/agents/providers/) rather than calling
an LLM backend directly - QuestionAnswerer has no idea whether that
provider is Ollama or ChatGPT's web UI, and does not need to. It is only
ever called after every deterministic option has been exhausted. A
question that matches nothing (an "unseen" question not anticipated by
the classifier) still flows through this same pipeline and still gets an
answer or a clear human-review reason - it is never rejected as
unrecognized.
"""
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.providers.base import ContextualAnswerProvider
from app.agents.schemas.job_analysis import JobAnalysis
from app.agents.schemas.question_answer import (
    AnswerLength,
    AnswerSource,
    LLMAnswerDraft,
    QuestionAnswer,
    QuestionCategory,
)
from app.agents.services.candidate_context import CandidateContext
from app.agents.services.candidate_context_service import CandidateContextService
from app.agents.services.deterministic_answers import try_deterministic_answer
from app.agents.services.job_analyzer import JobAnalyzer
from app.agents.services.knockout_evaluator import (
    evaluate_knockout,
    is_knockout_question,
)
from app.agents.services.question_classifier import (
    classify_question,
    normalize_question,
)
from app.services import answer_bank_service

logger = logging.getLogger(__name__)

# Below this, an LLM-generated answer is flagged for human review even
# though the model itself claimed sufficient information - a defensive
# second layer on top of has_sufficient_information, since a model's own
# self-reported confidence is a signal, not a guarantee.
CONFIDENCE_REVIEW_THRESHOLD = 0.5


def job_context_text(job_analysis: JobAnalysis | None) -> str:
    if job_analysis is None:
        return "No job description was provided."
    lines = [
        f"Job title: {job_analysis.job_title or 'Not specified'}",
        f"Company: {job_analysis.company or 'Not specified'}",
    ]
    if job_analysis.required_skills:
        lines.append("Required skills: " + ", ".join(job_analysis.required_skills))
    if job_analysis.responsibilities:
        lines.append("Responsibilities: " + "; ".join(job_analysis.responsibilities))
    return "\n".join(lines)


class QuestionAnswerer:
    def __init__(
        self,
        provider: ContextualAnswerProvider,
        job_analyzer: JobAnalyzer,
        context_service: CandidateContextService | None = None,
    ):
        self._provider = provider
        self._job_analyzer = job_analyzer
        # Optional/defaulted so every existing call site that constructs
        # QuestionAnswerer with just (provider, job_analyzer) keeps working
        # unchanged - CandidateContextService itself is read-only and has
        # no per-request state, so a shared default instance is safe.
        self._context_service = context_service or CandidateContextService()

    async def answer(
        self,
        db: AsyncSession,
        question: str,
        context: CandidateContext,
        answer_length: AnswerLength = AnswerLength.MEDIUM,
        job_description: str | None = None,
        form_context: str | None = None,
    ) -> QuestionAnswer:
        normalized = normalize_question(question)
        category = classify_question(question)

        def make(**overrides) -> QuestionAnswer:
            fields = dict(
                question=question,
                normalized_question=normalized,
                category=category,
                answer=None,
                source=AnswerSource.HUMAN_REQUIRED,
                confidence=0.0,
                requires_human_review=True,
                reason=None,
            )
            fields.update(overrides)
            return QuestionAnswer(**fields)

        if category == QuestionCategory.SENSITIVE:
            return make(
                reason="Sensitive/demographic questions always require human review."
            )

        if is_knockout_question(question):
            job_analysis_for_knockout: JobAnalysis | None = None
            # Only spend an Ollama call analyzing the job if this specific
            # knockout question actually needs it (education/experience
            # requirement comparisons) - most knockout questions (relocation,
            # work authorization, backlogs, shift) don't.
            needs_job_context = any(
                kw in question.lower() for kw in ("required experience", "required degree", "minimum")
            )
            if needs_job_context and job_description and job_description.strip():
                job_analysis_for_knockout = await self._job_analyzer.analyze(job_description)

            knockout_result = evaluate_knockout(question, context, job_analysis_for_knockout)
            if knockout_result is not None:
                answer_text, requires_review, reason = knockout_result
                return make(
                    category=QuestionCategory.KNOCKOUT,
                    answer=answer_text,
                    source=AnswerSource.HUMAN_REQUIRED if requires_review else AnswerSource.PROFILE,
                    confidence=0.0 if requires_review else 1.0,
                    requires_human_review=requires_review,
                    reason=reason,
                )
            # Not a knockout topic this evaluator recognizes - fall through
            # to the normal pipeline below (still never guesses a yes/no).

        if category == QuestionCategory.SALARY:
            deterministic_salary = try_deterministic_answer(question, category, context)
            if deterministic_salary is not None:
                answer_text, source = deterministic_salary
                return make(answer=answer_text, source=source, confidence=1.0, requires_human_review=False)
            return make(reason="No salary/compensation expectation is on file.")

        deterministic = try_deterministic_answer(question, category, context)
        if deterministic is not None:
            answer_text, source = deterministic
            return make(answer=answer_text, source=source, confidence=1.0, requires_human_review=False)

        saved = await answer_bank_service.find_by_normalized_question(db, question)
        if saved is not None:
            return make(
                answer=saved.answer,
                source=AnswerSource.ANSWER_BANK,
                confidence=1.0,
                requires_human_review=False,
                reason="Matched a saved answer bank entry.",
            )

        # Phase 7B: deterministic technology/skill-evidence resolution
        # ("Do you have experience with X?", "Have you used Y?") - checked
        # by question SHAPE, independent of category, same pattern as
        # knockout questions. Never falls through to the AI once this
        # shape is recognized - see CandidateContextService for why.
        tech_result = self._context_service.resolve_technology_question(question, context)
        if tech_result is not None:
            answer_text, requires_review, reason, _evidence = tech_result
            return make(
                answer=answer_text,
                source=AnswerSource.HUMAN_REQUIRED if requires_review else AnswerSource.CANDIDATE_CONTEXT,
                confidence=0.0 if requires_review else 1.0,
                requires_human_review=requires_review,
                reason=reason,
            )

        if category == QuestionCategory.WORK_AUTHORIZATION:
            return make(reason="Work authorization status is not on file.")

        if not context.has_any_data():
            return make(reason="No candidate information available yet to answer this question.")

        job_analysis: JobAnalysis | None = None
        if job_description and job_description.strip():
            job_analysis = await self._job_analyzer.analyze(job_description)

        draft = await self._draft_answer(
            question, category, context, job_analysis, form_context, answer_length
        )

        if not draft.has_sufficient_information:
            return make(
                category=QuestionCategory.HUMAN_REVIEW,
                confidence=draft.confidence,
                reason=draft.reason or "Insufficient information to answer this factually.",
            )

        requires_review = draft.confidence < CONFIDENCE_REVIEW_THRESHOLD
        return make(
            answer=draft.answer,
            source=AnswerSource.LLM,
            confidence=draft.confidence,
            requires_human_review=requires_review,
            reason="Low model confidence - please review." if requires_review else None,
        )

    async def _draft_answer(
        self,
        question: str,
        category: QuestionCategory,
        context: CandidateContext,
        job_analysis: JobAnalysis | None,
        form_context: str | None,
        answer_length: AnswerLength,
    ) -> LLMAnswerDraft:
        # Phase 7B data minimization: technical categories get only the
        # skills/experience/projects slice of the context, never DOB/
        # address/phone/salary/work-authorization (see
        # CandidateContextService.build_context_text_for_category) - every
        # other category is unaffected.
        context_text = self._context_service.build_context_text_for_category(context, category)
        return await self._provider.draft_answer(
            question=question,
            category=category,
            candidate_context=context_text,
            job_context=job_context_text(job_analysis),
            form_context=form_context,
            answer_length=answer_length,
        )
