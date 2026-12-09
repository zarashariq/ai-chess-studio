"""Opening learning repertoire and tactical puzzle-solving endpoints."""

from __future__ import annotations

import chess
from flask import Blueprint, current_app, jsonify, request, session

from ai.curriculum import OPENINGS, PUZZLES

learning_bp = Blueprint("learning", __name__, url_prefix="/api/learning")


@learning_bp.get("/openings")
def list_openings():
    return jsonify({"openings": OPENINGS})


@learning_bp.post("/openings/<opening_id>/progress")
def save_opening_progress(opening_id: str):
    data = request.get_json(silent=True) or {}
    completed = bool(data.get("completed", False))
    db = current_app.extensions["db"]
    db.record_opening_progress(session.get("user_id"), opening_id, completed)
    return jsonify({"ok": True})


@learning_bp.get("/puzzles")
def list_puzzles():
    safe_puzzles = [
        {
            "id": p["id"],
            "title": p["title"],
            "theme": p["theme"],
            "difficulty": p["difficulty"],
            "rating": p["rating"],
            "fen": p["fen"],
            "solution": p["solution"],
            "hint": p["hint"],
            "explanation": p["explanation"],
            "side_to_move": "white" if chess.Board(p["fen"]).turn == chess.WHITE else "black",
        }
        for p in PUZZLES
    ]
    return jsonify({"puzzles": safe_puzzles})


@learning_bp.post("/puzzles/<puzzle_id>/attempt")
def record_puzzle(puzzle_id: str):
    data = request.get_json(silent=True) or {}
    solved = bool(data.get("solved", False))
    hints_used = int(data.get("hints_used", 0))
    db = current_app.extensions["db"]
    db.record_puzzle_attempt(session.get("user_id"), puzzle_id, solved, hints_used)
    return jsonify({"ok": True})
