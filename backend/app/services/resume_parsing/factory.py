from app.services.resume_parsing.base import ResumeParser, ResumeParsingError
from app.services.resume_parsing.docx_parser import DocxResumeParser
from app.services.resume_parsing.pdf_parser import PdfResumeParser

_PARSERS: dict[str, type[ResumeParser]] = {
    "pdf": PdfResumeParser,
    "docx": DocxResumeParser,
}

SUPPORTED_FILE_TYPES = tuple(_PARSERS.keys())


def get_parser_for(file_type: str) -> ResumeParser:
    parser_cls = _PARSERS.get(file_type.lower().lstrip("."))
    if parser_cls is None:
        raise ResumeParsingError(f"Unsupported resume file type: {file_type!r}")
    return parser_cls()
