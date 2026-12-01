"""Editable public pages: Team Overview and Getting Involved.

Anyone can read. Only approved mentors and captains can edit. The body is rich
text and is sanitized server-side with the same allowlist as news posts.
"""

from flask import Blueprint, g, jsonify, request

from backend import db
from backend.models import SitePage
from backend.routes.news import _clean_body
from backend.security import permission_required

bp = Blueprint("site_pages", __name__, url_prefix="/api/pages")

PAGE_KEYS = ("about", "team-overview", "getting-involved")


def _unknown():
    return jsonify(error={"code": "not_found", "message": "Page not found."}), 404


@bp.get("/<key>")
def get_page(key):
    if key not in PAGE_KEYS:
        return _unknown()
    page = db.session.get(SitePage, key)
    if page is None:
        return jsonify(page={"key": key, "title": "", "body": "", "updated_at": None})
    return jsonify(page=page.to_dict())


@bp.put("/<key>")
@permission_required("edit_site_pages")
def update_page(key):
    if key not in PAGE_KEYS:
        return _unknown()
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    body = _clean_body(data.get("body") or "")
    if len(title) > 200:
        return (
            jsonify(
                error={
                    "code": "validation_error",
                    "message": "Invalid input.",
                    "details": {"title": "Title must be 200 characters or fewer."},
                }
            ),
            422,
        )
    page = db.session.get(SitePage, key)
    if page is None:
        page = SitePage(key=key)
        db.session.add(page)
    page.title = title
    page.body = body
    page.updated_by_id = g.current_user.id
    db.session.commit()
    return jsonify(page=page.to_dict())
