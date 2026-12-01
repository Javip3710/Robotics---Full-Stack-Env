"""Help tickets.

Anyone may submit a ticket (public form). Only approved mentors and captains
may list or update tickets; contact details are never exposed publicly.
"""

import threading
import time
from urllib.parse import urlparse

from flask import Blueprint, jsonify, request

from backend import db
from backend.models import Ticket
from backend.security import permission_required

bp = Blueprint("tickets", __name__, url_prefix="/api/tickets")

FIELDS = ("electrical", "mechanical", "programming", "cad", "manufacturing")
STATUSES = ("open", "resolved")
DRIVE_HOSTS = {"drive.google.com", "docs.google.com"}

# Basic spam protection for the public form: per-IP limit held in memory
# (resets on restart and is not shared between server processes).
RATE_LIMIT = 5
RATE_WINDOW_SECONDS = 3600
_hits: dict = {}
_lock = threading.Lock()


def _rate_limited(ip):
    now = time.time()
    with _lock:
        recent = [t for t in _hits.get(ip, []) if now - t < RATE_WINDOW_SECONDS]
        if len(recent) >= RATE_LIMIT:
            _hits[ip] = recent
            return True
        recent.append(now)
        _hits[ip] = recent
    return False


def _verr(details):
    return jsonify(error={"code": "validation_error", "message": "Invalid input.", "details": details}), 422


@bp.post("")
def submit_ticket():
    data = request.get_json(silent=True) or {}
    # Honeypot: real users never see or fill this field. Pretend success to bots.
    if data.get("website"):
        return jsonify(ok=True), 201
    team = (data.get("team") or "").strip()
    field = (data.get("field") or "").strip()
    description = (data.get("description") or "").strip()
    drive_link = (data.get("drive_link") or "").strip()
    contact = (data.get("contact") or "").strip()
    errors = {}
    if not team:
        errors["team"] = "Team number or name is required."
    elif len(team) > 120:
        errors["team"] = "Keep this under 120 characters."
    if field not in FIELDS:
        errors["field"] = "Choose a field."
    if not description:
        errors["description"] = "A short description is required."
    elif len(description) > 1000:
        errors["description"] = "Keep the description under 1000 characters."
    if not contact:
        errors["contact"] = "Contact info is required."
    elif len(contact) > 200:
        errors["contact"] = "Keep this under 200 characters."
    if drive_link:
        parsed = urlparse(drive_link)
        if parsed.scheme != "https" or parsed.hostname not in DRIVE_HOSTS or len(drive_link) > 500:
            errors["drive_link"] = "Enter a Google Drive link (https://drive.google.com/...)."
    if errors:
        return _verr(errors)
    if _rate_limited(request.remote_addr or "unknown"):
        return (
            jsonify(error={"code": "rate_limited", "message": "Too many tickets from this connection. Try again later."}),
            429,
        )
    ticket = Ticket(
        team=team, field=field, description=description, drive_link=drive_link or None, contact=contact
    )
    db.session.add(ticket)
    db.session.commit()
    return jsonify(ok=True), 201


@bp.get("")
@permission_required("view_tickets")
def list_tickets():
    status = request.args.get("status")
    query = Ticket.query
    if status in STATUSES:
        query = query.filter_by(status=status)
    tickets = query.order_by(Ticket.created_at.desc()).all()
    return jsonify(items=[t.to_dict() for t in tickets], total=len(tickets))


@bp.patch("/<int:ticket_id>")
@permission_required("view_tickets")
def update_ticket(ticket_id):
    ticket = db.session.get(Ticket, ticket_id)
    if ticket is None:
        return jsonify(error={"code": "not_found", "message": "Ticket not found."}), 404
    data = request.get_json(silent=True) or {}
    if data.get("status") not in STATUSES:
        return _verr({"status": "Status must be open or resolved."})
    ticket.status = data["status"]
    db.session.commit()
    return jsonify(ticket.to_dict())
