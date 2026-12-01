"""Documentation endpoints with public/internal visibility."""

import os
import re
import uuid

from flask import Blueprint, current_app, g, jsonify, request, send_from_directory

from backend import db
from backend.models import Document
from backend.security import active_required, load_current_user, permission_required

bp = Blueprint("documents", __name__, url_prefix="/api/documents")

ALLOWED_FILE_EXTENSIONS = {
    ".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".csv",
    ".txt", ".md", ".png", ".jpg", ".jpeg", ".gif", ".webp",
}
MAX_FILE_BYTES = 20 * 1024 * 1024  # 20 MB


def _file_dir():
    d = os.path.join(os.environ.get("DATA_DIR") or current_app.instance_path, "document_files")
    os.makedirs(d, exist_ok=True)
    return d


def _verr(details, status=422):
    return jsonify(error={"code": "validation_error", "message": "Invalid input.", "details": details}), status


def _payload():
    """JSON or multipart form data, as a plain dict."""
    if request.files or request.mimetype == "multipart/form-data":
        return request.form.to_dict()
    return request.get_json(silent=True) or {}


def _read_upload():
    """Return (data, original_name, ext, error_details). All None if no file sent."""
    file = request.files.get("file")
    if file is None or not (file.filename or ""):
        return None, None, None, None
    name = os.path.basename(file.filename)
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_FILE_EXTENSIONS:
        return None, None, None, {"file": "Unsupported file type."}
    data = file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        return None, None, None, {"file": "Files must be 20 MB or smaller."}
    if not data:
        return None, None, None, {"file": "The file is empty."}
    return data, name[:255], ext, None


def _save_file(data, ext):
    stored = f"{uuid.uuid4().hex}{ext}"
    with open(os.path.join(_file_dir(), stored), "wb") as out:
        out.write(data)
    return stored


def _remove_file(stored):
    if stored:
        try:
            os.remove(os.path.join(_file_dir(), stored))
        except OSError:
            pass


SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _may_see_internal():
    user = load_current_user()
    return user is not None and user.status == "approved"


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    base = slug or "document"
    candidate = base
    n = 1
    while Document.query.filter_by(slug=candidate).first() is not None:
        n += 1
        candidate = f"{base}-{n}"
    return candidate


@bp.get("")
def list_documents():
    """Public listing shows public documents only; approved members also see internal ones.

    Query params: ?category=, ?search= (title/category substring), ?visibility=
    (approved members only).
    """
    query = Document.query
    if not _may_see_internal():
        query = query.filter_by(visibility="public")
    else:
        visibility = request.args.get("visibility")
        if visibility in ("public", "internal"):
            query = query.filter_by(visibility=visibility)
    category = request.args.get("category")
    if category:
        query = query.filter(Document.category.ilike(f"%{category}%"))
    search = request.args.get("search")
    if search:
        like = f"%{search}%"
        query = query.filter((Document.title.ilike(like)) | (Document.body.ilike(like)))
    docs = query.order_by(Document.category, Document.title).all()
    return jsonify(items=[d.to_dict() for d in docs], total=len(docs))


@bp.get("/categories")
def list_categories():
    query = Document.query
    if not _may_see_internal():
        query = query.filter_by(visibility="public")
    categories = sorted({d.category for d in query.all()})
    return jsonify(items=categories)


@bp.get("/<slug>")
def get_document(slug):
    doc = Document.query.filter_by(slug=slug).first()
    if doc is None:
        return jsonify(error={"code": "not_found", "message": "Document not found."}), 404
    if doc.visibility == "internal" and not _may_see_internal():
        return jsonify(error={"code": "forbidden", "message": "This document is internal."}), 403
    return jsonify(doc.to_dict())


@bp.get("/<slug>/file")
def download_file(slug):
    doc = Document.query.filter_by(slug=slug).first()
    if doc is None or not doc.file_stored_name:
        return jsonify(error={"code": "not_found", "message": "File not found."}), 404
    if doc.visibility == "internal" and not _may_see_internal():
        return jsonify(error={"code": "forbidden", "message": "This document is internal."}), 403
    return send_from_directory(
        _file_dir(), doc.file_stored_name, as_attachment=True, download_name=doc.file_name or doc.file_stored_name
    )


@bp.post("")
@permission_required("manage_documents")
def create_document():
    data = _payload()
    title = (data.get("title") or "").strip()
    body = (data.get("body") or "").strip()
    category = (data.get("category") or "General").strip() or "General"
    visibility = data.get("visibility", "public")
    file_data, file_name, ext, file_err = _read_upload()
    errors = {}
    if len(title) < 3:
        errors["title"] = "Title is required."
    if file_err:
        errors.update(file_err)
    if file_data is None and len(body) < 3:
        errors["body"] = "Add a description or upload a file."
    if visibility not in ("public", "internal"):
        errors["visibility"] = "Visibility must be public or internal."
    if errors:
        return _verr(errors)
    doc = Document(
        slug=_slugify(title),
        title=title,
        category=category,
        body=body,
        visibility=visibility,
        updated_by_id=g.current_user.id,
    )
    if file_data is not None:
        doc.file_stored_name = _save_file(file_data, ext)
        doc.file_name = file_name
    db.session.add(doc)
    db.session.commit()
    return jsonify(doc.to_dict()), 201


@bp.patch("/<slug>")
@permission_required("manage_documents")
def update_document(slug):
    doc = Document.query.filter_by(slug=slug).first()
    if doc is None:
        return jsonify(error={"code": "not_found", "message": "Document not found."}), 404
    data = _payload()
    file_data, file_name, ext, file_err = _read_upload()
    remove_file = str(data.get("remove_file", "")).lower() in ("1", "true")
    if file_err:
        return _verr(file_err)
    if "title" in data:
        title = (data.get("title") or "").strip()
        if len(title) < 3:
            return _verr({"title": "Title is required."})
        doc.title = title
    if "body" in data:
        body = (data.get("body") or "").strip()
        will_have_file = (file_data is not None) or (doc.file_stored_name and not remove_file)
        if len(body) < 3 and not will_have_file:
            return _verr({"body": "Add a description or upload a file."})
        doc.body = body
    if "category" in data:
        doc.category = (data.get("category") or "General").strip() or "General"
    if "visibility" in data:
        if data["visibility"] not in ("public", "internal"):
            return _verr({"visibility": "Visibility must be public or internal."})
        doc.visibility = data["visibility"]
    old = doc.file_stored_name
    if file_data is not None:
        doc.file_stored_name = _save_file(file_data, ext)
        doc.file_name = file_name
        _remove_file(old)
    elif remove_file and old:
        if len((doc.body or "").strip()) < 3:
            return _verr({"body": "Add a description before removing the only file."})
        doc.file_stored_name = None
        doc.file_name = None
        _remove_file(old)
    doc.updated_by_id = g.current_user.id
    db.session.commit()
    return jsonify(doc.to_dict())
