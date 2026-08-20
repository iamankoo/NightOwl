"""API-level tests for /api/jobs/* - queue CRUD, resume override, CSV
export, and the company-only processing path (no browser/AI needed)."""
import csv
import io
import json

import httpx

from tests.test_ai import (
    VALID_ASSESSMENT,
    VALID_EXTRACTION,
    clear_ollama_override,
    override_ollama,
)


def _job_analysis_then_resume_assessment_handler(payload: dict):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "Resume text" in body["prompt"]:
            return httpx.Response(200, json={"response": json.dumps(VALID_ASSESSMENT)})
        return httpx.Response(200, json={"response": json.dumps(payload)})

    return handler


async def test_match_job_from_raw_description_returns_explainable_result(client):
    override_ollama(_job_analysis_then_resume_assessment_handler(VALID_EXTRACTION))
    try:
        response = await client.post(
            "/api/jobs/match",
            json={"job_description": "We need a backend engineer skilled in Python and FastAPI. Remote, India."},
        )
    finally:
        clear_ollama_override()

    assert response.status_code == 200
    body = response.json()
    assert body["job_id"] is None
    assert "overall_score" in body
    assert body["recommendation"] in (
        "strong_match", "good_match", "weak_match", "not_recommended", "human_review",
    )
    assert body["skill_match"]["matched_required"] or body["skill_match"]["missing_required"]
    assert "human_review_required" in body


async def test_match_job_requires_queue_item_or_description(client):
    response = await client.post("/api/jobs/match", json={})
    assert response.status_code == 400


async def test_match_job_never_creates_application_or_moves_queue_status(client):
    submitted = await client.post(
        "/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/match-test"}]}
    )
    item_id = submitted.json()["results"][0]["item"]["id"]

    before = await client.get(f"/api/jobs/queue/{item_id}")
    assert before.json()["status"] == "pending"

    applications_before = await client.get("/api/jobs/applications")
    assert applications_before.json() == []

    response = await client.post("/api/jobs/match", json={"queue_item_id": item_id})
    assert response.status_code == 400  # no job_description extracted yet - never silently scraped

    after = await client.get(f"/api/jobs/queue/{item_id}")
    assert after.json()["status"] == "pending"  # untouched by the match attempt

    applications_after = await client.get("/api/jobs/applications")
    assert applications_after.json() == []


async def test_submit_single_url_creates_queue_item(client):
    response = await client.post(
        "/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/1"}]}
    )
    assert response.status_code == 201
    body = response.json()
    assert len(body["results"]) == 1
    assert body["results"][0]["created"] is True
    assert body["results"][0]["item"]["status"] == "pending"


async def test_submit_multiple_urls_and_a_company(client):
    response = await client.post(
        "/api/jobs/queue",
        json={
            "items": [
                {"type": "url", "value": "https://example.com/job/1"},
                {"type": "url", "value": "https://example.com/job/2"},
                {"type": "company", "value": "Example Corp"},
            ]
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert len(body["results"]) == 3
    assert all(r["created"] for r in body["results"])
    assert body["results"][2]["item"]["input_type"] == "company"


async def test_duplicate_url_submission_is_reported_not_silently_dropped(client):
    await client.post("/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/1"}]})
    response = await client.post(
        "/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/1/"}]}
    )
    body = response.json()
    assert body["results"][0]["created"] is False
    assert body["results"][0]["duplicate_of"] is not None


async def test_list_queue_returns_created_items(client):
    await client.post("/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/1"}]})
    response = await client.get("/api/jobs/queue")
    assert response.status_code == 200
    items = response.json()
    assert any(i["job_url"] == "https://example.com/job/1" for i in items)


async def test_get_single_queue_item(client):
    create_resp = await client.post(
        "/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/1"}]}
    )
    item_id = create_resp.json()["results"][0]["item"]["id"]

    response = await client.get(f"/api/jobs/queue/{item_id}")
    assert response.status_code == 200
    assert response.json()["id"] == item_id


async def test_get_missing_queue_item_returns_404(client):
    response = await client.get("/api/jobs/queue/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


async def test_cancel_pending_item(client):
    create_resp = await client.post(
        "/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/1"}]}
    )
    item_id = create_resp.json()["results"][0]["item"]["id"]

    response = await client.post(f"/api/jobs/queue/{item_id}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


async def test_cancel_twice_fails_second_time(client):
    create_resp = await client.post(
        "/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/1"}]}
    )
    item_id = create_resp.json()["results"][0]["item"]["id"]
    await client.post(f"/api/jobs/queue/{item_id}/cancel")

    response = await client.post(f"/api/jobs/queue/{item_id}/cancel")
    assert response.status_code == 400


async def test_delete_pending_item(client):
    create_resp = await client.post(
        "/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/1"}]}
    )
    item_id = create_resp.json()["results"][0]["item"]["id"]

    response = await client.delete(f"/api/jobs/queue/{item_id}")
    assert response.status_code == 204
    assert (await client.get(f"/api/jobs/queue/{item_id}")).status_code == 404


async def test_process_next_on_empty_queue_returns_null(client):
    response = await client.post("/api/jobs/queue/process-next")
    assert response.status_code == 200
    assert response.json() is None


async def test_process_next_routes_company_item_to_discovery_required(client):
    """auto_discover_company_careers defaults to True (Phase 7E) - real
    CompanyDiscoveryService discovery is real browser/network activity,
    so this test isolates itself with a fake discovery service (never a
    live call to an actual "Netflix") rather than relying on that setting
    being off. See app/core/config.py's docstring for why this is safe to
    enable by default."""
    from app.api.deps import get_company_discovery_service
    from app.discovery.results import CompanyDiscoveryResult
    from app.main import app as fastapi_app

    class _FakeDiscoveryService:
        async def discover(self, db, company_name, chosen_domain=None, force_refresh=False):
            return CompanyDiscoveryResult(
                company_name=company_name, requires_human_review=True,
                review_reason="Could not confidently verify the official domain (fake/test double).",
            )

    fastapi_app.dependency_overrides[get_company_discovery_service] = lambda: _FakeDiscoveryService()
    try:
        await client.post("/api/jobs/queue", json={"items": [{"type": "company", "value": "Netflix"}]})

        response = await client.post("/api/jobs/queue/process-next")
    finally:
        fastapi_app.dependency_overrides.pop(get_company_discovery_service, None)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "company_discovery_required"
    assert body["company_name"] == "Netflix"


async def test_resume_endpoint_rejects_non_paused_item(client):
    create_resp = await client.post(
        "/api/jobs/queue", json={"items": [{"type": "url", "value": "https://example.com/job/1"}]}
    )
    item_id = create_resp.json()["results"][0]["item"]["id"]

    response = await client.post(f"/api/jobs/queue/{item_id}/resume")
    assert response.status_code == 400


async def test_export_csv_has_expected_headers(client):
    response = await client.get("/api/jobs/applications/export.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")

    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows[0] == [
        "Company",
        "Role",
        "Job URL",
        "Application URL",
        "Resume",
        "Status",
        "Submission Confirmed",
        "Applied Date",
        "Error",
        "Confirmation",
    ]


async def test_list_applications_empty_by_default(client):
    response = await client.get("/api/jobs/applications")
    assert response.status_code == 200
    assert response.json() == []
