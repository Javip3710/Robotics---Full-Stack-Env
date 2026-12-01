"""FRC Robotics Team Portal — Flask application factory."""

import os

from flask import Flask, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def _is_api_request():
    from flask import request

    return request.path.startswith("/api/")


def _normalize_db_url(url: str) -> str:
    """Accept the URLs hosted providers hand out and pick the installed driver."""
    for prefix, target in (
        ("postgres://", "postgresql+psycopg://"),
        ("postgresql://", "postgresql+psycopg://"),
        ("mysql://", "mysql+pymysql://"),
    ):
        if url.startswith(prefix):
            return target + url[len(prefix):]
    return url


def _prepare_db(url: str):
    """Return (url, engine options) for the configured database."""
    url = _normalize_db_url(url)
    opts = {}
    if not url.startswith("sqlite"):
        # Small pool: managed free/dev plans cap connections (Aiven PostgreSQL: 20).
        opts.update(pool_pre_ping=True, pool_recycle=280, pool_size=5, max_overflow=3)
    if url.startswith("mysql+pymysql://"):
        # Aiven gives mysql://...?ssl-mode=REQUIRED, which PyMySQL does not understand.
        from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query))
        mode = (query.pop("ssl-mode", None) or query.pop("ssl_mode", None) or "").upper()
        if mode and mode != "DISABLED":
            opts["connect_args"] = {"ssl": {"verify_mode": "none"}}  # encrypted
        url = urlunsplit(parts._replace(query=urlencode(query)))
    return url, opts


def request_is_api():
    return _is_api_request()


def create_app():
    app = Flask(__name__, static_folder=None)

    is_prod = os.environ.get("APP_ENV", "development").lower() == "production"
    secret = os.environ.get("SECRET_KEY")
    if not secret:
        if is_prod:
            raise RuntimeError("SECRET_KEY must be set when APP_ENV=production.")
        secret = "Robotics-FullStackTesting"  # development/testing only
    if is_prod and len(secret) < 32:
        raise RuntimeError("SECRET_KEY must be at least 32 characters in production.")
    app.config["SECRET_KEY"] = secret
    app.config["IS_PRODUCTION"] = is_prod
    app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
    db_url, engine_opts = _prepare_db(os.environ.get("DATABASE_URL", "sqlite:///frc_portal.db"))
    app.config["SQLALCHEMY_DATABASE_URI"] = db_url
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = engine_opts
    app.config["TOKEN_TTL_SECONDS"] = int(
        os.environ.get("TOKEN_TTL_SECONDS", str(60 * 60 * 12))
    )

    # Behind Cloudflare (and a tunnel/proxy) trust one hop of forwarded headers.
    if os.environ.get("TRUST_PROXY", "1" if is_prod else "0") == "1":
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)

    cors_origins = os.environ.get("FLASK_CORS_ORIGINS")
    if cors_origins:
        CORS(
            app,
            resources={r"/api/*": {"origins": [o.strip() for o in cors_origins.split(",")]}},
        )


    from backend.routes import auth, documents, events, inventory, members, news, scouting, site_pages, tickets, uploads

    for module in (auth, news, documents, events, members, scouting, inventory, site_pages, tickets, uploads):
        app.register_blueprint(module.bp)

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if app.config["IS_PRODUCTION"]:
            resp.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        if request_is_api():
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.errorhandler(404)
    def not_found(e):
        if _is_api_request():
            return jsonify(error={"code": "not_found", "message": "Resource not found."}), 404
        return e

    @app.errorhandler(405)
    def method_not_allowed(e):
        if _is_api_request():
            return (
                jsonify(error={"code": "method_not_allowed", "message": "Method not allowed."}),
                405,
            )
        return e

    @app.errorhandler(500)
    def server_error(e):
        if _is_api_request():
            return (
                jsonify(error={"code": "server_error", "message": "Internal server error."}),
                500,
            )
        return e

    with app.app_context():
        db.create_all()
        _add_missing_columns()

    return app


def _add_missing_columns():
    """Non-destructive upgrade: add new nullable columns to existing tables."""
    from sqlalchemy import inspect, text

    insp = inspect(db.engine)
    tables = insp.get_table_names()
    for table in ("documents", "news_posts"):
        if table not in tables:
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        with db.engine.begin() as conn:
            if "file_stored_name" not in have:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN file_stored_name VARCHAR(80)"))
            if "file_name" not in have:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN file_name VARCHAR(255)"))
