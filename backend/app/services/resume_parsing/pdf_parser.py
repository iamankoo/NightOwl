from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.services.resume_parsing.base import (
    ParsedResume,
    ResumeParser,
    ResumeParsingError,
)


class PdfResumeParser(ResumeParser):
    def parse(self, content: bytes) -> ParsedResume:
        import io

        try:
            reader = PdfReader(io.BytesIO(content))
        except (PdfReadError, ValueError) as exc:
            raise ResumeParsingError(f"Could not read PDF file: {exc}") from exc

        if reader.is_encrypted:
            raise ResumeParsingError("PDF is password-protected and cannot be read")

        try:
            pages_text = [page.extract_text() or "" for page in reader.pages]
        except Exception as exc:  # pypdf can raise various parser errors
            raise ResumeParsingError(f"Failed to extract text from PDF: {exc}") from exc

        text = "\n".join(pages_text).strip()
        if not text:
            raise ResumeParsingError("No extractable text found in PDF")

        return ParsedResume(text=text)
