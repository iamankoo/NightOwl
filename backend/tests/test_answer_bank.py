from app.services import answer_bank_service


def test_normalize_question_strips_case_punctuation_and_whitespace():
    assert (
        answer_bank_service.normalize_question("  What is YOUR email??  ")
        == "what is your email"
    )
    assert answer_bank_service.normalize_question(
        "What is your email?"
    ) == answer_bank_service.normalize_question("what is your email")


async def test_create_answer_derives_normalized_question(client):
    response = await client.post(
        "/api/answer-bank",
        json={
            "question": "What is your GitHub?",
            "answer": "https://github.com/example",
            "category": "links",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["question"] == "What is your GitHub?"
    assert body["normalized_question"] == "what is your github"
    assert body["category"] == "links"


async def test_update_answer_recomputes_normalized_question(client):
    created = await client.post(
        "/api/answer-bank",
        json={"question": "Why this company?", "answer": "Because...", "category": None},
    )
    answer_id = created.json()["id"]

    updated = await client.put(
        f"/api/answer-bank/{answer_id}",
        json={
            "question": "Why do you want to work here?",
            "answer": "Because of the mission.",
            "category": "motivation",
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["normalized_question"] == "why do you want to work here"


async def test_create_answer_with_tags(client):
    response = await client.post(
        "/api/answer-bank",
        json={
            "question": "What is your notice period?",
            "answer": "2 weeks.",
            "category": "availability",
            "tags": ["availability", "notice"],
        },
    )
    assert response.status_code == 201
    assert response.json()["tags"] == ["availability", "notice"]


async def test_list_and_delete_answer(client):
    created = await client.post(
        "/api/answer-bank",
        json={"question": "Are you authorized to work?", "answer": "Yes.", "category": None},
    )
    answer_id = created.json()["id"]

    listed = await client.get("/api/answer-bank")
    assert len(listed.json()) == 1

    deleted = await client.delete(f"/api/answer-bank/{answer_id}")
    assert deleted.status_code == 204

    after = await client.get("/api/answer-bank")
    assert after.json() == []


async def test_find_by_normalized_question_matches_regardless_of_formatting(
    client, db_session
):
    await client.post(
        "/api/answer-bank",
        json={
            "question": "What is your email address?",
            "answer": "candidate@example.com",
            "category": "personal",
        },
    )

    found = await answer_bank_service.find_by_normalized_question(
        db_session, "what is your EMAIL address?!"
    )
    assert found is not None
    assert found.answer == "candidate@example.com"

    not_found = await answer_bank_service.find_by_normalized_question(
        db_session, "describe a challenging project"
    )
    assert not_found is None
