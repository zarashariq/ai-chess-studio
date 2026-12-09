"""AI position evaluation and full post-game coaching analysis routes."""

from __future__ import annotations

import chess
from flask import Blueprint, current_app, jsonify, request

from ai.game_analyzer import analyze_game

analysis_bp = Blueprint("analysis", __name__, url_prefix="/api/analysis")


@analysis_bp.post("/position")
def evaluate_position():
    data = request.get_json(silent=True) or {}
    fen = data.get("fen")
    game_uuid = data.get("game_uuid")

    if not fen and game_uuid:
        game = current_app.extensions["games"].get(game_uuid)
        if game:
            fen = game.to_dict()["fen"]

    if not fen:
        return jsonify({"error": "Provide either fen or game_uuid."}), 400

    try:
        board = chess.Board(fen)
    except ValueError as exc:
        return jsonify({"error": f"Invalid FEN: {exc}"}), 400

    depth = int(data.get("depth", 12))
    multipv = int(data.get("multipv", 3))
    engine = current_app.extensions["engine"]
    result = engine.evaluate_position(board, depth=min(18, max(4, depth)), time_limit=0.30, multipv=min(5, max(1, multipv)))
    return jsonify({"evaluation": result})


@analysis_bp.post("/game")
def analyze_completed_game():
    data = request.get_json(silent=True) or {}
    game_uuid = data.get("game_uuid")
    pgn_str = data.get("pgn")
    moves_uci = data.get("moves_uci")
    start_fen = data.get("start_fen", chess.STARTING_FEN)
    player_color = data.get("player_color", "white")

    db = current_app.extensions["db"]
    engine = current_app.extensions["engine"]

    if game_uuid:
        # Check live session first, then stored DB match
        live = current_app.extensions["games"].get(game_uuid)
        if live:
            state = live.to_dict()
            moves_uci = state["moves_uci"]
            start_fen = state["start_fen"]
            player_color = state["player_color"]
            pgn_str = state["pgn"]
        else:
            stored = db.get_match(game_uuid)
            if not stored:
                return jsonify({"error": "Game not found."}), 404
            if stored.get("analysis"):
                return jsonify({"analysis": stored["analysis"], "match": stored})
            pgn_str = stored["pgn"]
            player_color = stored["player_color"]

    try:
        report = analyze_game(
            engine_manager=engine,
            pgn_str=pgn_str,
            moves_uci=moves_uci,
            start_fen=start_fen,
            player_color=player_color,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    if game_uuid and db.get_match(game_uuid):
        db.save_match_analysis(game_uuid, report)

    return jsonify({"analysis": report})
