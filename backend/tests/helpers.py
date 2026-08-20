"""Helpers for building minimal, valid PDF/DOCX fixtures in-memory for
resume upload/parsing tests, without needing any real resume files
checked into the repository.
"""
import io


def make_minimal_pdf(text: str = "Hello Resume") -> bytes:
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/Resources<</Font<</F1 4 0 R>>>>"
        b"/MediaBox[0 0 300 300]/Contents 5 0 R>>",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    stream_content = f"BT /F1 18 Tf 10 150 Td ({text}) Tj ET".encode()
    objects.append(
        f"<</Length {len(stream_content)}>>\nstream\n".encode()
        + stream_content
        + b"\nendstream"
    )

    body = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"

    xref_offset = len(body)
    count = len(objects) + 1
    xref = f"xref\n0 {count}\n0000000000 65535 f \n".encode()
    for off in offsets:
        xref += f"{off:010d} 00000 n \n".encode()
    trailer = (
        f"trailer\n<</Size {count}/Root 1 0 R>>\nstartxref\n{xref_offset}\n%%EOF"
    ).encode()

    body += xref + trailer
    return bytes(body)


def make_minimal_docx(text: str = "Hello Resume") -> bytes:
    import docx

    document = docx.Document()
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_empty_docx() -> bytes:
    import docx

    document = docx.Document()
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
