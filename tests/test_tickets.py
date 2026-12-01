from tests.conftest import auth

GOOD = {
    "team": "Team 1234 Gearheads",
    "field": "cad",
    "description": "Need help with a drivetrain model.",
    "contact": "mentor@example.com",
}


def _reset():
    from backend.routes import tickets

    tickets._hits.clear()


def test_public_submit_and_staff_view(client):
    _reset()
    assert client.post("/api/tickets", json=GOOD).status_code == 201
    assert client.get("/api/tickets").status_code == 401
    for role in ("lead", "member", "pending"):
        assert client.get("/api/tickets", headers=auth(client, role)).status_code == 403
    for role in ("captain", "mentor"):
        items = client.get("/api/tickets", headers=auth(client, role)).get_json()["items"]
        assert items[0]["team"] == GOOD["team"] and items[0]["status"] == "open"
    tid = items[0]["id"]
    assert client.patch(f"/api/tickets/{tid}", json={"status": "resolved"}, headers=auth(client, "lead")).status_code == 403
    r = client.patch(f"/api/tickets/{tid}", json={"status": "resolved"}, headers=auth(client, "captain"))
    assert r.get_json()["status"] == "resolved"


def test_ticket_validation(client):
    _reset()
    for bad in (
        {**GOOD, "team": " "},
        {**GOOD, "field": "plumbing"},
        {**GOOD, "description": ""},
        {**GOOD, "contact": ""},
        {**GOOD, "drive_link": "http://evil.example/x"},
        {**GOOD, "drive_link": "https://drive.google.com.evil.example/x"},
    ):
        assert client.post("/api/tickets", json=bad).status_code == 422
    ok = {**GOOD, "drive_link": "https://drive.google.com/file/d/abc/view"}
    assert client.post("/api/tickets", json=ok).status_code == 201


def test_ticket_spam_controls(client):
    _reset()
    assert client.post("/api/tickets", json={**GOOD, "website": "spam"}).status_code == 201
    assert client.get("/api/tickets", headers=auth(client, "mentor")).get_json()["total"] == 0
    for _ in range(5):
        assert client.post("/api/tickets", json=GOOD).status_code == 201
    assert client.post("/api/tickets", json=GOOD).status_code == 429
