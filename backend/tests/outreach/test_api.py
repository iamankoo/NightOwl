"""HTTP-level tests for /api/outreach/* (Phase 6D spec sections 34/42).
Uses the real route -> OutreachComposer/OutreachSendService dependency
chain via the `client`/`db_session`/`storage` fixtures (tests/conftest.py),
so nothing here calls a real Gmail account or ChatGPT/Ollama.
"""
import pytest
from sqlalchemy import delete

from app.models.candidate_availability_rule import CandidateAvailabilityRule
from app.models.candidate_profile import CandidateProfile


@pytest.fixture(autouse=True)
async def _clear_shared_tables(db_session):
    """Isolate from the migration-seeded availability rules/templates and
    any real candidate profile - see tests/outreach/test_availability_service.py."""
    await db_session.execute(delete(CandidateAvailabilityRule))
    await db_session.execute(delete(CandidateProfile))
    await db_session.commit()


async def seed_profile(client) -> None:
    response = await client.put(
        "/api/profile",
        json={
            "first_name": "Ada",
            "last_name": "Lovelace",
            "email": "ada@example.com",
            "preferred_roles": [],
            "preferred_locations": [],
            "preferred_career_paths": [],
            "areas_of_interest": [],
        },
    )
    assert response.status_code == 200, response.text


async def test_template_crud_lifecycle(client, db_session):
    create_response = await client.post(
        "/api/outreach/templates",
        json={
            "name": "Test Template",
            "outreach_type": "recruiter_outreach",
            "subject_template": "Subject {{candidate.name}}",
            "body_template": "Body {{candidate.name}}",
        },
    )
    assert create_response.status_code == 201, create_response.text
    template_id = create_response.json()["id"]

    list_response = await client.get("/api/outreach/templates")
    assert any(t["id"] == template_id for t in list_response.json())

    update_response = await client.put(f"/api/outreach/templates/{template_id}", json={"is_active": False})
    assert update_response.status_code == 200
    assert update_response.json()["is_active"] is False

    delete_response = await client.delete(f"/api/outreach/templates/{template_id}")
    assert delete_response.status_code == 204

    missing_update = await client.put(f"/api/outreach/templates/{template_id}", json={"is_active": True})
    assert missing_update.status_code == 404


async def test_template_create_with_bad_enum_returns_422(client):
    response = await client.post(
        "/api/outreach/templates",
        json={
            "name": "Bad",
            "outreach_type": "not_a_real_type",
            "subject_template": "S",
            "body_template": "B",
        },
    )
    assert response.status_code == 422


async def test_template_preview_renders_against_real_candidate_data_without_persisting(client):
    await seed_profile(client)

    response = await client.post(
        "/api/outreach/templates/preview",
        json={"subject_template": "Hi {{candidate.name}}", "body_template": "{{candidate.availability}}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert "Ada Lovelace" in body["subject"]
    assert body["unresolved_variables"] == []

    history = await client.get("/api/outreach/history")
    assert history.json() == []


async def test_availability_rules_crud_and_snapshot(client):
    create_response = await client.post(
        "/api/outreach/availability-rules",
        json={"opportunity_type": "internship", "available_immediately": True},
    )
    assert create_response.status_code == 201
    rule_id = create_response.json()["id"]

    snapshot = await client.get("/api/outreach/availability")
    assert any(r["opportunity_type"] == "internship" and r["available"] for r in snapshot.json())

    update_response = await client.put(
        f"/api/outreach/availability-rules/{rule_id}", json={"available_immediately": False, "available_from": "2026-12-15"}
    )
    assert update_response.status_code == 200
    assert update_response.json()["available_from"] == "2026-12-15"

    delete_response = await client.delete(f"/api/outreach/availability-rules/{rule_id}")
    assert delete_response.status_code == 204

    missing = await client.get("/api/outreach/availability-rules")
    assert all(r["id"] != rule_id for r in missing.json())

    not_found = await client.put(f"/api/outreach/availability-rules/{rule_id}", json={"available_immediately": True})
    assert not_found.status_code == 404


async def test_invalid_recipient_email_returns_422_before_reaching_composer(client):
    response = await client.post(
        "/api/outreach/draft",
        json={
            "recipient_email": "not-an-email",
            "company_name": "Acme",
            "opportunity_type": "internship",
            "outreach_type": "recruiter_outreach",
        },
    )
    assert response.status_code == 422


async def test_draft_persists_and_is_retrievable_and_listed_in_history(client):
    await seed_profile(client)
    await client.post("/api/outreach/availability-rules", json={"opportunity_type": "internship", "available_immediately": True})

    draft_response = await client.post(
        "/api/outreach/draft",
        json={
            "recipient_email": "recruiter@acme.com",
            "recipient_first_name": "Alex",
            "company_name": "Acme",
            "role_title": "Backend Intern",
            "opportunity_type": "internship",
            "outreach_type": "recruiter_outreach",
        },
    )
    assert draft_response.status_code == 201, draft_response.text
    draft_id = draft_response.json()["id"]
    assert draft_id is not None

    get_response = await client.get(f"/api/outreach/{draft_id}")
    assert get_response.status_code == 200
    assert get_response.json()["company_name"] == "Acme"

    history_response = await client.get("/api/outreach/history")
    assert any(item["id"] == draft_id for item in history_response.json())


async def test_preview_does_not_persist_anything(client):
    await seed_profile(client)
    await client.post("/api/outreach/availability-rules", json={"opportunity_type": "internship", "available_immediately": True})

    before = await client.get("/api/outreach/history")
    before_count = len(before.json())

    preview_response = await client.post(
        "/api/outreach/preview",
        json={
            "recipient_email": "recruiter@acme.com",
            "company_name": "Acme",
            "opportunity_type": "internship",
            "outreach_type": "recruiter_outreach",
        },
    )
    assert preview_response.status_code == 200
    assert preview_response.json()["id"] is None

    after = await client.get("/api/outreach/history")
    assert len(after.json()) == before_count


async def test_send_on_invalid_draft_returns_409(client):
    await seed_profile(client)
    # No availability rule configured for internship -> draft is invalid/
    # requires human review.
    draft_response = await client.post(
        "/api/outreach/draft",
        json={
            "recipient_email": "recruiter@acme.com",
            "company_name": "Acme",
            "opportunity_type": "internship",
            "outreach_type": "recruiter_outreach",
        },
    )
    draft_id = draft_response.json()["id"]

    send_response = await client.post("/api/outreach/send", json={"outreach_email_id": draft_id})
    assert send_response.status_code == 409
    assert send_response.json()["detail"]


async def test_send_unknown_id_returns_404(client):
    import uuid

    response = await client.post("/api/outreach/send", json={"outreach_email_id": str(uuid.uuid4())})
    assert response.status_code == 404


async def test_job_linked_draft_carries_through_company_role_and_resume(client, db_session):
    await seed_profile(client)
    await client.post("/api/outreach/availability-rules", json={"opportunity_type": "full_time", "work_mode": "remote", "available_immediately": True})

    from app.db.repositories import job_queue_repository, resume_repository
    from app.models.job_queue_item import QueueInputType, QueueStatus
    from app.models.resume import ExtractionStatus

    resume = await resume_repository.create_resume(
        db_session,
        original_filename="ada.pdf",
        display_name="Ada Resume",
        file_path="ada.pdf",
        file_type="pdf",
        file_size=10,
        extraction_status=ExtractionStatus.SUCCESS,
    )
    resume_id = resume.id
    queue_item = await job_queue_repository.create(
        db_session,
        input_type=QueueInputType.URL,
        input_value="https://example.com/job",
        status=QueueStatus.READY_TO_APPLY,
        company_name="Globex",
        role_title="Platform Engineer",
        selected_resume_id=resume_id,
    )
    queue_item_id = queue_item.id

    draft_response = await client.post(
        "/api/outreach/draft",
        json={
            "recipient_email": "recruiter@globex.com",
            "company_name": "Globex",
            "role_title": "Platform Engineer",
            "opportunity_type": "full_time",
            "work_mode": "remote",
            "outreach_type": "recruiter_outreach",
            "queue_item_id": str(queue_item_id),
            "attach_resume": True,
        },
    )
    assert draft_response.status_code == 201, draft_response.text
    body = draft_response.json()
    assert body["company_name"] == "Globex"
    assert body["role_title"] == "Platform Engineer"
    assert body["resume_id"] == str(resume_id)
