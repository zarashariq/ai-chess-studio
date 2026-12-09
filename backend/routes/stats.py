"""Dashboard statistics and match history routes."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request, session

stats_bp = Blueprint("stats", __name__, url_prefix="/api/stats")


@stats_bp.get("/dashboard")
def dashboard():
    db = current_app.extensions["db"]
    user_id = session.get("user_id")
    # Show user's stats when logged in, or global/guest stats when playing as guest
    stats = db.get_dashboard_stats(user_id=user_id)
    return jsonify({"stats": stats})


@stats_bp.get("/matches")
def list_matches():
    db = current_app.extensions["db"]
    user_id = session.get("user_id")
    limit = min(100, max(1, int(request.args.get("limit", 25))))
    matches = db.list_matches(user_id=user_id, limit=limit)
    return jsonify({"matches": matches})


@stats_bp.get("/matches/<game_uuid>")
def get_match(game_uuid: str):
    db = current_app.extensions["db"]
    match = db.get_match(game_uuid)
    if not match:
        return jsonify({"error": "Match not found."}), 404
    return jsonify({"match": match})
