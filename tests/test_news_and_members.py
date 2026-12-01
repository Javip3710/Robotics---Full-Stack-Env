"""Tests for lead news publishing, rich-text sanitization, image uploads,
and mentor-only member deletion."""

import io

from tests.conftest import auth


# --- News publishing -----------------------------------------------------------


def test_lead_can_create_news(client):
    resp = client.post(
        "/api/news",
        json={"title": "Lead Update", "summary": "summary text", "body": "body text", "published": True},
        headers=auth(client, "lead"),
    )
    assert resp.status_code == 201, resp.get_json()
    assert resp.get_json()["post"]["published"] is True


def test_news_body_is_sanitized_server_side(client):
    resp = client.post(
        "/api/news",
        json={
            "title": "Tricky Title",
            "summary": "summary text",
            "body": (
                "<p onclick='evil()'>Hello</p>"
                "<script>alert('xss')</script>"
                "<img src='/api/uploads/x.png' onerror='evil()'>"
                "<iframe src='https://evil.example'></iframe>"
            ),
            "published": True,
        },
        headers=auth(client, "mentor"),
    )
    assert resp.status_code == 201, resp.get_json()
    body = resp.get_json()["post"]["body"]
    assert "script" not in body
    assert "onclick" not in body
    assert "onerror" not in body
    assert "iframe" not in body
    assert "evil.example" not in body
    # Allowed markup survives.
    assert "<p>Hello</p>" in body
    assert "<img src=\"/api/uploads/x.png\">" in body


# --- Image uploads --------------------------------------------------------------


def test_upload_requires_news_permission(client):
    # Anonymous and regular members cannot upload.
    assert client.post("/api/uploads").status_code == 401
    resp = client.post("/api/uploads", headers=auth(client, "member"))
    assert resp.status_code == 403

    # Leads may upload.
    data = {"file": (io.BytesIO(b"\x89PNG\r\n\x1a\nfakepng"), "photo.png")}
    resp = client.post("/api/uploads", data=data, content_type="multipart/form-data", headers=auth(client, "lead"))
    assert resp.status_code == 201, resp.get_json()
    payload = resp.get_json()
    assert payload["url"].startswith("/api/uploads/")

    # The stored image is publicly viewable (news images are public content).
    resp = client.get(payload["url"])
    assert resp.status_code == 200


def test_upload_rejects_non_images_and_oversize(client):
    headers = auth(client, "mentor")
    resp = client.post(
        "/api/uploads",
        data={"file": (io.BytesIO(b"not an image"), "virus.exe")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert resp.status_code == 422

    resp = client.post(
        "/api/uploads",
        data={"file": (io.BytesIO(b"x" * (5 * 1024 * 1024 + 1)), "big.png")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert resp.status_code == 422


def test_upload_serving_rejects_path_traversal(client):
    for bad in ("../application.py", "abcdef", "deadbeef" * 4 + ".php", "x.png"):
        resp = client.get(f"/api/uploads/{bad}")
        assert resp.status_code == 404, bad


# --- Member deletion -------------------------------------------------------------


def test_only_mentors_can_delete_members(client):
    target = client.get("/api/members", headers=auth(client, "mentor")).get_json()["items"]
    member_id = next(m["id"] for m in target if m["role"] == "member" and m["status"] == "approved")

    assert client.delete(f"/api/members/{member_id}").status_code == 401
    assert client.delete(f"/api/members/{member_id}", headers=auth(client, "member")).status_code == 403
    assert client.delete(f"/api/members/{member_id}", headers=auth(client, "captain")).status_code == 403

    resp = client.delete(f"/api/members/{member_id}", headers=auth(client, "mentor"))
    assert resp.status_code == 200
    assert resp.get_json() == {"ok": True}

    # The member is gone.
    resp = client.get(f"/api/members/{member_id}", headers=auth(client, "mentor"))
    assert resp.status_code == 404


def test_mentor_cannot_delete_themselves(client):
    mentor_id = client.get("/api/members", headers=auth(client, "mentor")).get_json()["items"]
    me = next(m["id"] for m in mentor_id if m["email"] == "mentor@test")
    resp = client.delete(f"/api/members/{me}", headers=auth(client, "mentor"))
    assert resp.status_code == 403


def test_deleted_members_content_survives_unlinked(client):
    from backend import db
    from backend.models import NewsPost, User

    with client.application.app_context():
        author = db.session.query(User).filter_by(role="member").first()
        db.session.add(NewsPost(title="Survivor", summary="s", body="b", author_id=author.id, published=True))
        db.session.commit()
        author_id = author.id

    resp = client.delete(f"/api/members/{author_id}", headers=auth(client, "mentor"))
    assert resp.status_code == 200

    listing = client.get("/api/news").get_json()
    post = next(p for p in listing["items"] if p["title"] == "Survivor")
    assert post["author"] is None
    assert post["author_id"] is None


# --- Role hierarchy and document files ---------------------------------------


def _uid(client, role):
    from tests.conftest import auth

    return client.get("/api/auth/me", headers=auth(client, role)).get_json()["user"]["id"]


def test_same_or_lower_rank_cannot_demote_or_suspend(client):
    from tests.conftest import auth

    mentor_id, captain_id, lead_id, member_id = (
        _uid(client, r) for r in ("mentor", "captain", "lead", "member")
    )
    cap = auth(client, "captain")
    # Captain cannot touch a mentor (higher)...
    assert client.patch(f"/api/members/{mentor_id}", json={"role": "member"}, headers=cap).status_code == 403
    assert client.post(f"/api/members/{mentor_id}/suspend", headers=cap).status_code == 403
    # ...and cannot promote someone above own rank.
    assert client.patch(f"/api/members/{lead_id}", json={"role": "mentor"}, headers=cap).status_code == 403
    # Captain can manage a lower role.
    assert client.patch(f"/api/members/{lead_id}", json={"role": "member"}, headers=cap).status_code == 200
    assert client.post(f"/api/members/{member_id}/suspend", headers=cap).status_code == 200
    # Mentor can demote a captain.
    men = auth(client, "mentor")
    assert client.patch(f"/api/members/{captain_id}", json={"role": "lead"}, headers=men).status_code == 200


def test_document_file_upload_and_download(client, tmp_path):
    import io

    from tests.conftest import auth

    client.application.instance_path = str(tmp_path)
    lead = auth(client, "lead")
    resp = client.post(
        "/api/documents",
        data={"title": "Build Guide", "visibility": "internal", "file": (io.BytesIO(b"%PDF-1"), "guide.pdf")},
        headers=lead,
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201, resp.get_json()
    doc = resp.get_json()
    assert doc["has_file"] and doc["file_name"] == "guide.pdf"
    assert client.get(f"/api/documents/{doc['slug']}/file").status_code == 403  # anonymous
    ok = client.get(f"/api/documents/{doc['slug']}/file", headers=auth(client, "member"))
    assert ok.status_code == 200 and ok.data == b"%PDF-1"
    bad = client.post(
        "/api/documents",
        data={"title": "Bad", "file": (io.BytesIO(b"x"), "evil.exe")},
        headers=lead,
        content_type="multipart/form-data",
    )
    assert bad.status_code == 422
    assert client.post("/api/documents", json={"title": "Nothing here"}, headers=lead).status_code == 422


def test_site_pages_edit_permissions(client):
    from tests.conftest import auth

    assert client.get("/api/pages/team-overview").get_json()["page"]["body"] == ""
    assert client.get("/api/pages/nope").status_code == 404
    payload = {"title": "Who we are", "body": "<p>Hi</p><script>x()</script>"}
    assert client.put("/api/pages/team-overview", json=payload).status_code == 401
    for role in ("lead", "member", "pending"):
        assert client.put("/api/pages/team-overview", json=payload, headers=auth(client, role)).status_code == 403
    for role in ("captain", "mentor"):
        assert client.put("/api/pages/getting-involved", json=payload, headers=auth(client, role)).status_code == 200
    page = client.get("/api/pages/getting-involved").get_json()["page"]
    assert page["title"] == "Who we are" and "<script" not in page["body"] and "<p>Hi</p>" in page["body"]
def test_news_file_attachment(client, tmp_path):
    import io

    from tests.conftest import auth

    client.application.instance_path = str(tmp_path)
    lead = auth(client, "lead")
    post = client.post(
        "/api/news", json={"title": "Hello", "summary": "Sum", "body": "<p>Body text</p>", "published": False}, headers=lead
    ).get_json()["post"]
    up = client.post(
        f"/api/news/{post['id']}/file",
        data={"file": (io.BytesIO(b"data"), "notes.pdf")},
        headers=lead,
        content_type="multipart/form-data",
    )
    assert up.status_code == 200 and up.get_json()["post"]["file_name"] == "notes.pdf"
    assert client.get(f"/api/news/{post['id']}/file").status_code == 403  # draft, anonymous
    assert client.get(f"/api/news/{post['id']}/file", headers=lead).data == b"data"
    assert client.post(f"/api/news/{post['id']}/file", headers=auth(client, "member")).status_code == 403
    client.patch(f"/api/news/{post['id']}", json={"published": True}, headers=lead)
    assert client.get(f"/api/news/{post['id']}/file").status_code == 200
    assert client.delete(f"/api/news/{post['id']}/file", headers=lead).status_code == 200
    assert client.get(f"/api/news/{post['id']}/file").status_code == 404


def test_about_page_is_editable_by_mentors_and_captains(client):
    from tests.conftest import auth

    body = {"title": "About", "body": "<p>We build robots.</p>"}
    assert client.put("/api/pages/about", json=body, headers=auth(client, "lead")).status_code == 403
    assert client.put("/api/pages/about", json=body, headers=auth(client, "captain")).status_code == 200
    assert "We build robots." in client.get("/api/pages/about").get_json()["page"]["body"]
