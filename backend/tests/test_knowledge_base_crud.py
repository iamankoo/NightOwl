"""One shared CRUD-lifecycle test, parametrized over every knowledge-base
entity built on the generic CRUD router (app/api/routes/crud_factory.py).
Answer bank is deliberately excluded here - it has its own custom
normalized_question logic and its own test file.
"""
import pytest

ENTITY_CASES = [
    pytest.param(
        "/api/education",
        {
            "institution": "MIT",
            "degree": "BSc Computer Science",
            "specialization": "AI",
            "graduation_year": 2020,
            "cgpa": 8.5,
            "description": "Focused on machine learning",
        },
        {
            "institution": "MIT (Updated)",
            "degree": "BSc Computer Science",
            "specialization": "AI",
            "graduation_year": 2020,
            "cgpa": 9.0,
            "description": "Focused on machine learning",
        },
        id="education",
    ),
    pytest.param(
        "/api/experience",
        {
            "experience_type": "internship",
            "company": "Acme Corp",
            "title": "Software Engineering Intern",
            "location": "Remote",
            "start_date": "Jun 2022",
            "end_date": "Aug 2022",
            "description": "Worked on backend APIs",
        },
        {
            "experience_type": "full_time",
            "company": "Acme Corp (Updated)",
            "title": "Software Engineer",
            "location": "Remote",
            "start_date": "Jun 2022",
            "end_date": None,
            "description": "Promoted to full-time",
        },
        id="experience",
    ),
    pytest.param(
        "/api/projects",
        {
            "name": "NightOwl",
            "description": "Local AI job automation platform",
            "link": "https://github.com/example/nightowl",
            "technologies": ["Python", "FastAPI", "Next.js"],
        },
        {
            "name": "NightOwl (Updated)",
            "description": "Local AI job automation platform",
            "link": "https://github.com/example/nightowl",
            "technologies": ["Python", "FastAPI", "Next.js", "MySQL"],
        },
        id="projects",
    ),
    pytest.param(
        "/api/skills",
        {"name": "Python", "category": "Programming Language"},
        {"name": "Python (Advanced)", "category": "Programming Language"},
        id="skills",
    ),
    pytest.param(
        "/api/certifications",
        {
            "name": "AWS Certified Developer",
            "issuing_organization": "Amazon",
            "issue_date": "2022-01-01",
            "expiration_date": "2025-01-01",
            "credential_id": "ABC123",
            "credential_url": "https://aws.amazon.com/verify/ABC123",
        },
        {
            "name": "AWS Certified Developer - Associate",
            "issuing_organization": "Amazon",
            "issue_date": "2022-01-01",
            "expiration_date": "2025-01-01",
            "credential_id": "ABC123",
            "credential_url": "https://aws.amazon.com/verify/ABC123",
        },
        id="certifications",
    ),
    pytest.param(
        "/api/achievements",
        {
            "title": "Hackathon Winner",
            "description": "Won first place at XYZ Hackathon",
            "achieved_date": "2021-05-01",
        },
        {
            "title": "Hackathon Winner (Regional Finals)",
            "description": "Won first place at XYZ Hackathon",
            "achieved_date": "2021-05-01",
        },
        id="achievements",
    ),
    pytest.param(
        "/api/school-education",
        {
            "school": "Delhi Public School",
            "board": "CBSE",
            "class_level": "12th",
            "passing_year": 2020,
            "percentage": 92.5,
            "cgpa": None,
        },
        {
            "school": "Delhi Public School (Updated)",
            "board": "CBSE",
            "class_level": "12th",
            "passing_year": 2020,
            "percentage": 93.0,
            "cgpa": None,
        },
        id="school-education",
    ),
    pytest.param(
        "/api/open-source",
        {
            "project_name": "FastAPI",
            "organization": "tiangolo",
            "contribution": "Fixed a bug in dependency injection",
            "pull_requests": 3,
            "issues": 1,
            "technologies": ["Python"],
            "description": "Contributed bug fixes",
            "url": "https://github.com/tiangolo/fastapi",
        },
        {
            "project_name": "FastAPI",
            "organization": "tiangolo",
            "contribution": "Fixed two bugs in dependency injection",
            "pull_requests": 4,
            "issues": 1,
            "technologies": ["Python"],
            "description": "Contributed bug fixes",
            "url": "https://github.com/tiangolo/fastapi",
        },
        id="open-source",
    ),
    pytest.param(
        "/api/research-publications",
        {
            "title": "Efficient Job Matching with LLMs",
            "publication_type": "paper",
            "organization": "University Lab",
            "role": "First author",
            "description": "A study on LLM-based resume matching",
            "url": "https://example.com/paper",
            "publication_date": "2024-06-01",
        },
        {
            "title": "Efficient Job Matching with LLMs (Revised)",
            "publication_type": "paper",
            "organization": "University Lab",
            "role": "First author",
            "description": "A study on LLM-based resume matching",
            "url": "https://example.com/paper",
            "publication_date": "2024-06-01",
        },
        id="research-publications",
    ),
    pytest.param(
        "/api/extracurriculars",
        {
            "organization": "Coding Club",
            "role": "President",
            "activity": "Weekly coding workshops",
            "start_date": "2022",
            "end_date": "2023",
            "responsibilities": "Organized weekly workshops",
            "achievements": "Grew membership by 40 members",
        },
        {
            "organization": "Coding Club",
            "role": "Vice President",
            "activity": "Weekly coding workshops",
            "start_date": "2022",
            "end_date": "2023",
            "responsibilities": "Organized weekly workshops",
            "achievements": "Grew membership by 40 members",
        },
        id="extracurriculars",
    ),
    pytest.param(
        "/api/languages",
        {
            "language": "English",
            "proficiency": "Fluent",
            "reading": "Fluent",
            "writing": "Fluent",
            "speaking": "Fluent",
        },
        {
            "language": "English",
            "proficiency": "Native",
            "reading": "Fluent",
            "writing": "Fluent",
            "speaking": "Fluent",
        },
        id="languages",
    ),
]


@pytest.mark.parametrize("prefix, create_payload, update_payload", ENTITY_CASES)
async def test_crud_lifecycle(client, prefix, create_payload, update_payload):
    empty = await client.get(prefix)
    assert empty.status_code == 200
    assert empty.json() == []

    created = await client.post(prefix, json=create_payload)
    assert created.status_code == 201
    item = created.json()
    item_id = item["id"]
    for key, value in create_payload.items():
        assert item[key] == value

    fetched = await client.get(f"{prefix}/{item_id}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == item_id

    listed = await client.get(prefix)
    assert len(listed.json()) == 1

    updated = await client.put(f"{prefix}/{item_id}", json=update_payload)
    assert updated.status_code == 200
    updated_body = updated.json()
    for key, value in update_payload.items():
        assert updated_body[key] == value

    deleted = await client.delete(f"{prefix}/{item_id}")
    assert deleted.status_code == 204

    after_delete = await client.get(f"{prefix}/{item_id}")
    assert after_delete.status_code == 404


@pytest.mark.parametrize("prefix, create_payload, update_payload", ENTITY_CASES)
async def test_update_and_delete_missing_item_return_404(
    client, prefix, create_payload, update_payload
):
    missing_id = "00000000-0000-0000-0000-000000000000"

    update_response = await client.put(f"{prefix}/{missing_id}", json=update_payload)
    assert update_response.status_code == 404

    delete_response = await client.delete(f"{prefix}/{missing_id}")
    assert delete_response.status_code == 404
