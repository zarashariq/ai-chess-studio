"""Game lifecycle, move validation, Stockfish AI turn, hints, undo/redo, and persistence."""

from __future__ import annotations

import time
from typing import Any

import chess
from flask import Blueprint, current_app, jsonify, request, session

from ai.stockfish_engine import DIFFICULTY_PROFILES
from backend.chess_service import ChessGameSession

game_bp = Blueprint("game", __name__, url_prefix="/api/game")


def _determine_outcome_for_user(game: ChessGameSession, status: dict[str, Any]) -> str | None:
    if not status["is_game_over"]:
        return None
    if game.mode in ("practice", "openings", "puzzles"):
        return "practice"
    winner = status.get("winner")
    if winner is None:
        return "draw"
    if game.mode == "local_2p":
        return "win" if winner == "white" else "loss"
    return "win" if winner == game.player_color else "loss"


def _persist_if_finished(game: ChessGameSession) -> None:
    state = game.to_dict()
    if not state["is_game_over"] or game.saved_to_db:
        return
    if game.mode in ("puzzles", "openings"):
        # Puzzles and openings track progress in their dedicated tables; only save full matches for play modes
        return

    db = current_app.extensions["db"]
    duration = max(1, int(time.time() - game.created_at_ts))
    outcome = _determine_outcome_for_user(game, state)
    db.save_match(
        user_id=game.user_id or session.get("user_id"),
        game_uuid=game.game_uuid,
        mode=game.mode,
        difficulty=game.difficulty if game.mode == "vs_ai" else None,
        player_color=game.player_color,
        white_name=game.white_name,
        black_name=game.black_name,
        result=state["result"],
        outcome_for_user=outcome,
        termination=state["termination"] or "completed",
        pgn=state["pgn"],
        final_fen=state["fen"],
        moves_count=len(state["move_history"]),
        duration_seconds=duration,
    )
    game.saved_to_db = True


@game_bp.post("/new")
def new_game():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "vs_ai")
    if mode not in ("vs_ai", "local_2p", "practice", "openings", "puzzles"):
        return jsonify({"error": f"Unsupported mode '{mode}'."}), 400

    difficulty = data.get("difficulty", "intermediate")
    if difficulty not in DIFFICULTY_PROFILES:
        difficulty = "intermediate"

    player_color = data.get("player_color", "white")
    if player_color not in ("white", "black"):
        player_color = "white"

    fen = data.get("fen") or chess.STARTING_FEN
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        return jsonify({"error": f"Invalid FEN: {exc}"}), 400

    user_id = session.get("user_id")
    db = current_app.extensions["db"]
    username = "Player"
    if user_id:
        user = db.get_user_by_id(user_id)
        if user:
            username = user["username"]

    diff_label = DIFFICULTY_PROFILES[difficulty].label
    if mode == "vs_ai":
        white_name = username if player_color == "white" else f"Stockfish ({diff_label})"
        black_name = f"Stockfish ({diff_label})" if player_color == "white" else username
    elif mode == "local_2p":
        white_name = data.get("white_name") or f"{username} (White)"
        black_name = data.get("black_name") or "Player 2 (Black)"
    else:
        white_name = data.get("white_name") or "White"
        black_name = data.get("black_name") or "Black"

    registry = current_app.extensions["games"]
    game = registry.create(
        mode=mode,
        difficulty=difficulty,
        player_color=player_color,
        white_name=white_name,
        black_name=black_name,
        user_id=user_id,
        start_fen=fen,
        board=board,
        opening_id=data.get("opening_id"),
        puzzle_id=data.get("puzzle_id"),
    )
    return jsonify({"game": game.to_dict()}), 201


@game_bp.get("/<game_uuid>")
def get_game(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404
    return jsonify({"game": game.to_dict()})


@game_bp.post("/<game_uuid>/move")
def play_move(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    data = request.get_json(silent=True) or {}
    uci = data.get("uci")
    if not uci and data.get("from") and data.get("to"):
        uci = f"{data['from']}{data['to']}{data.get('promotion') or ''}"

    if not uci:
        return jsonify({"error": "Missing move coordinates or UCI string."}), 400

    try:
        move_entry = game.make_move(uci)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    _persist_if_finished(game)
    return jsonify({"move": move_entry, "game": game.to_dict()})


@game_bp.post("/<game_uuid>/ai-move")
def ai_move(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    if game.to_dict()["is_game_over"]:
        return jsonify({"error": "Game is already over."}), 400

    data = request.get_json(silent=True) or {}
    difficulty = data.get("difficulty") or game.difficulty
    if difficulty in DIFFICULTY_PROFILES:
        game.difficulty = difficulty

    engine = current_app.extensions["engine"]
    with game.lock:
        board_snapshot = game.board.copy()

    ai_choice = engine.choose_move(board_snapshot, difficulty=game.difficulty)
    try:
        move_entry = game.make_move(ai_choice["uci"])
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    _persist_if_finished(game)
    return jsonify({"ai_move": ai_choice, "move": move_entry, "game": game.to_dict()})


@game_bp.post("/<game_uuid>/hint")
def hint(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    with game.lock:
        if game.board.is_game_over():
            return jsonify({"error": "Game is already over."}), 400
        board_snapshot = game.board.copy()

    engine = current_app.extensions["engine"]
    hint_data = engine.get_hint(board_snapshot)
    return jsonify({"hint": hint_data})


@game_bp.post("/<game_uuid>/undo")
def undo(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    data = request.get_json(silent=True) or {}
    steps = int(data.get("steps", 1))
    undone = game.undo(steps=steps)
    return jsonify({"undone": undone, "game": game.to_dict()})


@game_bp.post("/<game_uuid>/redo")
def redo(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    data = request.get_json(silent=True) or {}
    steps = int(data.get("steps", 1))
    redone = game.redo(steps=steps)
    return jsonify({"redone": redone, "game": game.to_dict()})


@game_bp.post("/<game_uuid>/restart")
def restart(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    data = request.get_json(silent=True) or {}
    fen = data.get("fen")
    if fen:
        try:
            chess.Board(fen)
        except ValueError as exc:
            return jsonify({"error": f"Invalid FEN: {exc}"}), 400
    game.reset(fen=fen or game.start_fen)
    return jsonify({"game": game.to_dict()})


@game_bp.post("/<game_uuid>/load-fen")
def load_fen(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    data = request.get_json(silent=True) or {}
    fen = (data.get("fen") or "").strip()
    try:
        chess.Board(fen)
    except ValueError as exc:
        return jsonify({"error": f"Invalid FEN: {exc}"}), 400

    game.reset(fen=fen)
    return jsonify({"game": game.to_dict()})


@game_bp.post("/<game_uuid>/resign")
def resign(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    data = request.get_json(silent=True) or {}
    side = data.get("side") or game.player_color
    game.resign(side)
    _persist_if_finished(game)
    return jsonify({"game": game.to_dict()})


@game_bp.post("/<game_uuid>/timeout")
def timeout(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    data = request.get_json(silent=True) or {}
    side = data.get("side") or ("white" if game.board.turn == chess.WHITE else "black")
    game.timeout(side)
    _persist_if_finished(game)
    return jsonify({"game": game.to_dict()})


@game_bp.post("/<game_uuid>/draw")
def agree_draw(game_uuid: str):
    registry = current_app.extensions["games"]
    game = registry.get(game_uuid)
    if not game:
        return jsonify({"error": "Game session not found."}), 404

    game.agree_draw()
    _persist_if_finished(game)
    return jsonify({"game": game.to_dict()})
