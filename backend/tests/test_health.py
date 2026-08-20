async def test_root(client):
    response = await client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "running"
    assert "name" in body


async def test_health_liveness(client):
    response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_db_reports_status(client):
    """DB health check should always return 200 with a status field,
    whether or not a live database is reachable in this environment.
    """
    response = await client.get("/api/health/db")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ok", "error"}
    assert "database" in body
