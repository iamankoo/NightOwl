from tests.helpers import make_empty_docx, make_minimal_docx, make_minimal_pdf


async def test_upload_pdf_resume_extracts_text(client):
    pdf_bytes = make_minimal_pdf("Jane Doe Software Engineer")
    response = await client.post(
        "/api/resumes",
        files={"file": ("jane_doe.pdf", pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["original_filename"] == "jane_doe.pdf"
    assert body["file_type"] == "pdf"
    assert body["extraction_status"] == "success"
    assert "Jane Doe" in body["extracted_text"]
    assert body["extraction_error"] is None


async def test_upload_docx_resume_extracts_text(client):
    docx_bytes = make_minimal_docx("John Smith Data Scientist")
    response = await client.post(
        "/api/resumes",
        files={
            "file": (
                "john_smith.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["file_type"] == "docx"
    assert body["extraction_status"] == "success"
    assert "John Smith" in body["extracted_text"]


async def test_upload_rejects_unsupported_file_type(client):
    response = await client.post(
        "/api/resumes",
        files={"file": ("notes.txt", b"just some text", "text/plain")},
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


async def test_upload_rejects_empty_file(client):
    response = await client.post(
        "/api/resumes",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert response.status_code == 400


async def test_upload_corrupted_pdf_marks_extraction_failed_not_success(client):
    response = await client.post(
        "/api/resumes",
        files={"file": ("broken.pdf", b"this is not a real pdf file", "application/pdf")},
    )
    # The upload itself succeeds (the file is stored) but must never claim
    # extraction succeeded when it didn't.
    assert response.status_code == 201
    body = response.json()
    assert body["extraction_status"] == "failed"
    assert body["extracted_text"] is None
    assert body["extraction_error"]


async def test_upload_docx_with_no_text_marks_extraction_failed(client):
    response = await client.post(
        "/api/resumes",
        files={
            "file": (
                "blank.docx",
                make_empty_docx(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["extraction_status"] == "failed"
    assert body["extracted_text"] is None


async def test_list_resumes_returns_uploaded_resumes_without_full_text(client):
    await client.post(
        "/api/resumes",
        files={"file": ("a.pdf", make_minimal_pdf("Resume A"), "application/pdf")},
    )
    await client.post(
        "/api/resumes",
        files={"file": ("b.pdf", make_minimal_pdf("Resume B"), "application/pdf")},
    )

    response = await client.get("/api/resumes")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 2
    assert "extracted_text" not in body[0]


async def test_get_resume_by_id_returns_full_detail(client):
    upload = await client.post(
        "/api/resumes",
        files={"file": ("c.pdf", make_minimal_pdf("Resume C"), "application/pdf")},
    )
    resume_id = upload.json()["id"]

    response = await client.get(f"/api/resumes/{resume_id}")
    assert response.status_code == 200
    assert response.json()["extracted_text"] == "Resume C"


async def test_get_resume_not_found(client):
    response = await client.get("/api/resumes/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


async def test_delete_resume_removes_it(client):
    upload = await client.post(
        "/api/resumes",
        files={"file": ("d.pdf", make_minimal_pdf("Resume D"), "application/pdf")},
    )
    resume_id = upload.json()["id"]

    delete_response = await client.delete(f"/api/resumes/{resume_id}")
    assert delete_response.status_code == 204

    get_response = await client.get(f"/api/resumes/{resume_id}")
    assert get_response.status_code == 404


async def test_delete_resume_not_found(client):
    response = await client.delete("/api/resumes/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
