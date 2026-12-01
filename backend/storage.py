"""File storage: local disk (dev) or Cloudflare R2 (production containers).

R2 is used when R2_BUCKET is set; it speaks the S3 API. Required env vars:
R2_BUCKET, R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY.
Files are namespaced by `kind` ("uploads" or "document_files").
"""

import mimetypes
import os
from functools import lru_cache

from flask import Response, current_app, jsonify, send_from_directory


def _use_r2() -> bool:
    return bool(os.environ.get("R2_BUCKET"))


@lru_cache(maxsize=1)
def _client():
    import boto3

    return boto3.client(
        "s3",
        endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )


def _local_dir(kind: str) -> str:
    d = os.path.join(os.environ.get("DATA_DIR") or current_app.instance_path, kind)
    os.makedirs(d, exist_ok=True)
    return d


def save(kind: str, name: str, data: bytes) -> None:
    if _use_r2():
        _client().put_object(Bucket=os.environ["R2_BUCKET"], Key=f"{kind}/{name}", Body=data)
        return
    with open(os.path.join(_local_dir(kind), name), "wb") as out:
        out.write(data)


def delete(kind: str, name: str) -> None:
    try:
        if _use_r2():
            _client().delete_object(Bucket=os.environ["R2_BUCKET"], Key=f"{kind}/{name}")
        else:
            os.remove(os.path.join(_local_dir(kind), name))
    except Exception:  # best effort; a missing file must not break the request
        pass


def send(kind: str, name: str, as_attachment: bool = False, download_name: str | None = None):
    if not _use_r2():
        return send_from_directory(
            _local_dir(kind), name, as_attachment=as_attachment, download_name=download_name
        )
    try:
        obj = _client().get_object(Bucket=os.environ["R2_BUCKET"], Key=f"{kind}/{name}")
    except Exception:
        return jsonify(error={"code": "not_found", "message": "File not found."}), 404
    resp = Response(
        obj["Body"].read(),
        mimetype=mimetypes.guess_type(name)[0] or "application/octet-stream",
    )
    if as_attachment:
        safe = (download_name or name).replace('"', "").replace("\r", "").replace("\n", "")
        resp.headers["Content-Disposition"] = f'attachment; filename="{safe}"'
    return resp
