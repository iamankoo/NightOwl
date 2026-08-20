import io

import docx
from docx.opc.exceptions import PackageNotFoundError

from app.services.resume_parsing.base import (
    ParsedResume,
    ResumeParser,
    ResumeParsingError,
)


class DocxResumeParser(ResumeParser):
    def parse(self, content: bytes) -> ParsedResume:
        try:
            document = docx.Document(io.BytesIO(content))
        except PackageNotFoundError as exc:
            raise ResumeParsingError(f"Could not read DOCX file: {exc}") from exc
        except Exception as exc:
            raise ResumeParsingError(f"Could not read DOCX file: {exc}") from exc

        paragraphs = [p.text for p in document.paragraphs if p.text.strip()]

        table_cells = [
            cell.text
            for table in document.tables
            for row in table.rows
            for cell in row.cells
            if cell.text.strip()
        ]

        text = "\n".join([*paragraphs, *table_cells]).strip()
        if not text:
            raise ResumeParsingError("No extractable text found in DOCX")

        return ParsedResume(text=text)
