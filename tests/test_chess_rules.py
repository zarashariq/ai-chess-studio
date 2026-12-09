"""Unit tests covering standard chess rules, special moves, draws, and undo/redo."""

import chess
import pytest

from backend.chess_service import ChessGameSession


def test_castling_kingside_and_queenside():
    # Both sides can castle kingside and queenside
    fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
    session = ChessGameSession(board=chess.Board(fen), start_fen=fen)

    entry = session.make_move("e1g1")
    assert entry["san"] == "O-O"
    assert entry["is_castling"] is True

    entry_b = session.make_move("e8c8")
    assert entry_b["san"] == "O-O-O"
    assert entry_b["is_castling"] is True


def test_castling_blocked_through_check():
    # Black rook on f8 attacks f1, preventing White O-O
    fen = "5r2/8/8/8/8/8/8/R3K2R w KQ - 0 1"
    session = ChessGameSession(board=chess.Board(fen), start_fen=fen)
    with pytest.raises(ValueError):
        session.make_move("e1g1")
    # Queenside castling is still legal
    entry = session.make_move("e1c1")
    assert entry["san"] == "O-O-O"


def test_en_passant_capture():
    session = ChessGameSession()
    for uci in ("e2e4", "a7a6", "e4e5", "d7d5"):
        session.make_move(uci)
    entry = session.make_move("e5d6")
    assert entry["is_en_passant"] is True
    assert entry["is_capture"] is True
    assert entry["san"] == "exd6"
    # Captured black pawn on d5 should be gone
    assert session.board.piece_at(chess.D5) is None


def test_pawn_promotion_all_pieces():
    for promo, expected_type in [("q", chess.QUEEN), ("r", chess.ROOK), ("b", chess.BISHOP), ("n", chess.KNIGHT)]:
        fen = "7k/4P3/8/8/8/8/8/4K3 w - - 0 1"
        session = ChessGameSession(board=chess.Board(fen), start_fen=fen)
        entry = session.make_move(f"e7e8{promo}")
        assert entry["promotion"] == promo
        piece = session.board.piece_at(chess.E8)
        assert piece is not None and piece.piece_type == expected_type


def test_fools_mate_checkmate_and_check_detection():
    session = ChessGameSession()
    for uci in ("f2f3", "e7e5", "g2g4", "d8h4"):
        session.make_move(uci)
    state = session.to_dict()
    assert state["is_game_over"] is True
    assert state["termination"] == "checkmate"
    assert state["result"] == "0-1"
    assert state["winner"] == "black"
    assert state["in_check"] is True
    assert state["check_square"] == "e1"


def test_stalemate_detection():
    # Black king on h8, white queen on f7, white king on g6 -> stalemate after Qf7
    fen = "7k/8/6K1/8/8/8/5Q2/8 w - - 0 1"
    session = ChessGameSession(board=chess.Board(fen), start_fen=fen)
    session.make_move("f2f7")
    state = session.to_dict()
    assert state["is_game_over"] is True
    assert state["termination"] == "stalemate"
    assert state["result"] == "1/2-1/2"
    assert state["winner"] is None


def test_insufficient_material_draw():
    fen = "4k3/8/8/8/8/8/4N3/4K3 w - - 0 1"
    session = ChessGameSession(board=chess.Board(fen), start_fen=fen)
    state = session.to_dict()
    assert state["is_game_over"] is True
    assert state["termination"] == "insufficient_material"
    assert state["result"] == "1/2-1/2"


def test_threefold_repetition_claimable_draw():
    session = ChessGameSession()
    cycle = ("g1f3", "g8f6", "f3g1", "f6g8")
    for _ in range(2):
        for mv in cycle:
            session.make_move(mv)
    state = session.to_dict()
    assert state["is_game_over"] is True
    assert state["termination"] == "threefold_repetition"
    assert state["result"] == "1/2-1/2"


def test_undo_redo_and_captured_pieces():
    session = ChessGameSession()
    session.make_move("e2e4")
    session.make_move("d7d5")
    session.make_move("e4d5")
    state = session.to_dict()
    assert state["captured"]["by_white"] == ["p"]
    assert state["captured"]["white_advantage"] == 1

    assert session.undo(steps=2) == 2
    assert len(session.to_dict()["move_history"]) == 1
    assert session.to_dict()["can_redo"] is True

    assert session.redo(steps=2) == 2
    assert len(session.to_dict()["move_history"]) == 3
    assert session.to_dict()["captured"]["by_white"] == ["p"]
