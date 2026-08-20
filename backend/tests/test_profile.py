async def test_get_profile_creates_default_profile(client):
    response = await client.get("/api/profile")
    assert response.status_code == 200
    body = response.json()
    assert body["first_name"] is None
    assert body["preferred_roles"] == []
    assert "id" in body


async def test_get_profile_is_idempotent(client):
    first = await client.get("/api/profile")
    second = await client.get("/api/profile")
    assert first.json()["id"] == second.json()["id"]


async def test_update_profile_persists_fields(client):
    payload = {
        "first_name": "Ada",
        "last_name": "Lovelace",
        "email": "ada@example.com",
        "phone": "555-0100",
        "location": "London, UK",
        "github": "https://github.com/ada",
        "linkedin": None,
        "portfolio": None,
        "preferred_roles": ["Software Engineer"],
        "preferred_locations": ["London", "Remote"],
        "remote_preference": "hybrid",
        "relocation_preference": "maybe",
        "work_authorization": "UK Citizen",
        "availability": "Immediate",
    }

    response = await client.put("/api/profile", json=payload)
    assert response.status_code == 200
    body = response.json()

    assert body["first_name"] == "Ada"
    assert body["email"] == "ada@example.com"
    assert body["preferred_roles"] == ["Software Engineer"]
    assert body["remote_preference"] == "hybrid"
    assert body["relocation_preference"] == "maybe"

    # persisted, not just echoed back
    fetched = await client.get("/api/profile")
    assert fetched.json()["first_name"] == "Ada"


async def test_update_profile_rejects_invalid_email(client):
    response = await client.put("/api/profile", json={"email": "not-an-email"})
    assert response.status_code == 422


async def test_update_profile_blank_preferred_roles_are_dropped(client):
    response = await client.put(
        "/api/profile", json={"preferred_roles": ["Engineer", "  ", "", "Manager"]}
    )
    assert response.status_code == 200
    assert response.json()["preferred_roles"] == ["Engineer", "Manager"]
