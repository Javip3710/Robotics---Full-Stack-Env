"""Image uploads for news posts.

Only users who may publish news can upload. Uploaded images are served
publicly (published news is public, so its images must be too).
"""

import os
import uuid

from flask import Blueprint, jsonify, request

from backend import storage

from backend.security import permission_required

bp = Blueprint("uploads", __name__, url_prefix="/api/uploads")

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


@bp.post("")
@permission_required("publish_news")
def upload_image():
    if "file" not in request.files:
        return jsonify(error={"code": "validation_error", "message": "No file provided."}), 422
    file = request.files["file"]
    filename = file.filename or ""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return (
            jsonify(
                error={
                    "code": "validation_error",
                    "message": "Images must be JPG, PNG, GIF, or WebP.",
                }
            ),
            422,
        )
    # Read the whole file first so the size check is real, not just the
    # Content-Length header (which clients can fake).
    data = file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return (
            jsonify(error={"code": "validation_error", "message": "Images must be 5 MB or smaller."}),
            422,
        )
    stored_name = f"{uuid.uuid4().hex}{ext}"
    storage.save("uploads", stored_name, data)
    return jsonify(url=f"/api/uploads/{stored_name}", filename=stored_name), 201


@bp.get("/<stored_name>")
def get_image(stored_name):
    # Only serve files we generated: hex name + allowed extension.
    base, ext = os.path.splitext(stored_name)
    if len(base) != 32 or not all(c in "0123456789abcdef" for c in base) or ext.lower() not in ALLOWED_EXTENSIONS:
        return jsonify(error={"code": "not_found", "message": "Image not found."}), 404
    resp = storage.send("uploads", stored_name)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp
