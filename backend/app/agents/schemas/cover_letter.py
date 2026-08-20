"""Structured cover letter generation.

LLMCoverLetterDraft is what we ask Ollama for - it must self-report
has_sufficient_information, the same factual-safety mechanism used for
question answering, so a candidate with a near-empty profile gets
requires_human_review instead of a fabricated, generic-sounding letter.
"""
import enum

from pydantic import BaseModel, Field


class CoverLetterStyle(str, enum.Enum):
    PROFESSIONAL = "professional"
    CONCISE = "concise"
    ENTHUSIASTIC = "enthusiastic"
    TECHNICAL = "technical"


class CoverLetterLength(str, enum.Enum):
    SHORT = "short"  # ~150 words
    STANDARD = "standard"  # ~250 words
    LONG = "long"  # ~400 words


class LLMCoverLetterDraft(BaseModel):
    cover_letter: str
    key_points_used: list[str] = Field(default_factory=list)
    factual_sources: list[str] = Field(default_factory=list)
    has_sufficient_information: bool
    reason: str | None = None


class CoverLetter(BaseModel):
    cover_letter: str
    cover_letter_markdown: str
    word_count: int
    key_points_used: list[str]
    factual_sources: list[str]
    requires_human_review: bool
    reason: str | None = None
