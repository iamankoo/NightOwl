"""Optional AI personalization for the {{ai.personalized_intro}} template
variable. Reuses the existing ContextualAnswerProvider abstraction
(ChatGPT Browser by default - see app/agents/providers/) rather than
creating a second AI provider or a second Playwright automation, per the
Phase 6D spec's "AI PROVIDER" section.

Only ever called when the caller explicitly asks for personalization
(OutreachComposer only invokes this when the request opts in - see
"Do NOT send every email through ChatGPT"). Grounded strictly in the same
CandidateContext text every other AI feature uses, so it can never surface
more than the candidate's own structured knowledge base; the provider
self-reports has_sufficient_information, and this returns used=False
rather than fabricating a generic-sounding intro when there isn't enough
to say.
"""
from app.agents.providers.base import ContextualAnswerProvider
from app.agents.schemas.question_answer import AnswerLength, QuestionCategory
from app.agents.services.candidate_context import CandidateContext

_MAX_INTRO_CHARS = 500


class OutreachPersonalizer:
    def __init__(self, provider: ContextualAnswerProvider):
        self._provider = provider

    async def personalize_intro(
        self,
        context: CandidateContext,
        company_name: str,
        role_title: str | None,
        outreach_type_label: str,
    ) -> tuple[str, bool]:
        """Returns (intro_text, was_used). intro_text is "" and was_used
        is False whenever there isn't enough grounded candidate
        information to write something factual - callers must never
        substitute a made-up sentence in that case."""
        if not context.has_any_data():
            return "", False

        role_clause = f" about the {role_title} role" if role_title else ""
        question = (
            f"Write ONE concise sentence (max 30 words) personalizing a {outreach_type_label} email "
            f"to a recruiter at {company_name}{role_clause}. Base it strictly on the candidate "
            "background provided below - do not invent experience, skills, projects, or facts not "
            "listed there. Do not include a greeting or sign-off, just the sentence itself."
        )
        job_context = f"Company: {company_name}\nRole: {role_title or 'Not specified'}"

        draft = await self._provider.draft_answer(
            question=question,
            category=QuestionCategory.OTHER,
            candidate_context=context.as_prompt_text(),
            job_context=job_context,
            form_context=None,
            answer_length=AnswerLength.SHORT,
        )

        if not draft.has_sufficient_information or not draft.answer.strip():
            return "", False

        return draft.answer.strip()[:_MAX_INTRO_CHARS], True
