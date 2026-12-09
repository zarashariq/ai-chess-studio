"""Integration tests for Stockfish AI engine, game analyzer, openings, and puzzles."""

import chess
import pytest

from ai.curriculum import OPENINGS, PUZZLES
from ai.game_analyzer import analyze_game
from ai.stockfish_engine import DIFFICULTY_PROFILES, StockfishManager
from backend.config import find_stockfish_binary


@pytest.fixture(scope="module")
def engine_manager():
    mgr = StockfishManager(find_stockfish_binary())
    yield mgr
    mgr.close()


def test_stockfish_is_available(engine_manager):
    status = engine_manager.status()
    assert status["available"] is True, f"Expected Stockfish binary to be detected, got {status}"
    assert "Stockfish" in status["engine_name"]


@pytest.mark.parametrize("difficulty", list(DIFFICULTY_PROFILES.keys()))
def test_ai_choose_move_all_difficulties(engine_manager, difficulty):
    board = chess.Board()
    choice = engine_manager.choose_move(board, difficulty=difficulty)
    move = chess.Move.from_uci(choice["uci"])
    assert move in board.legal_moves
    assert choice["difficulty"] == difficulty
    assert choice["san"]


def test_ai_hint_and_mate_in_one(engine_manager):
    # Back-rank mate in 1: Re2-e8#
    board = chess.Board("6k1/5ppp/8/8/8/8/4RPPP/6K1 w - - 0 1")
    hint = engine_manager.get_hint(board)
    assert hint["uci"] == "e2e8"
    assert hint["mate_in"] == 1
    assert "checkmate" in hint["reason"].lower()


def test_post_game_analyzer_detects_blunder(engine_manager):
    # White hangs the Queen on h5 to Nf6? Wait: 1. e4 e5 2. Qh5 Nc6 3. Qxf7+? No, 3. Qg4 Nf6 4. Qxg7?? Rg8 -> or Fool's mate!
    # In Fool's Mate: 1. f3 e5 2. g4 Qh4# -> 2. g4 walks into mate in 1!
    report = analyze_game(
        engine_manager=engine_manager,
        moves_uci=["f2f3", "e7e5", "g2g4", "d8h4"],
        player_color="white",
    )
    assert report["total_plies"] == 4
    g4_ply = report["moves"][2]
    assert g4_ply["san"] == "g4"
    assert g4_ply["classification"] == "blunder"
    assert g4_ply["best_move_uci"] != "g2g4"
    assert report["summary"]["white"]["blunder"] >= 1
    assert len(report["improvement_suggestions"]) >= 1


def test_all_openings_are_100_percent_legal():
    for opening in OPENINGS:
        board = chess.Board()
        for step in opening["line"]:
            mv = chess.Move.from_uci(step["uci"])
            assert mv in board.legal_moves, f"Illegal move {step['uci']} in opening {opening['id']}"
            assert board.san(mv) == step["san"], f"SAN mismatch in {opening['id']}: {board.san(mv)} != {step['san']}"
            board.push(mv)


def test_all_puzzles_are_valid_and_legal():
    for puzzle in PUZZLES:
        board = chess.Board(puzzle["fen"])
        for uci in puzzle["solution"]:
            mv = chess.Move.from_uci(uci)
            assert mv in board.legal_moves, f"Illegal solution move {uci} in puzzle {puzzle['id']}"
            board.push(mv)
        if "mate" in puzzle["theme"].lower() or "sacrifice" in puzzle["theme"].lower() or "deflection" in puzzle["theme"].lower():
            assert board.is_checkmate(), f"Expected checkmate at end of puzzle {puzzle['id']}"
