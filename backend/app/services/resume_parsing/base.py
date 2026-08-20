"""Shared interface for resume text-extraction parsers."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


class ResumeParsingError(Exception):
    """Raised when a resume file cannot be reliably parsed.

    Covers corrupted files, unsupported/unreadable content, and documents
    that contain no extractable text. Callers must not treat this as a
    successful extraction.
    """


@dataclass
class ParsedResume:
    text: str


class ResumeParser(ABC):
    @abstractmethod
    def parse(self, content: bytes) -> ParsedResume:
        """Extract text from raw file bytes.

        Raises ResumeParsingError if the file is corrupted, empty, or no
        text could be extracted.
        """
