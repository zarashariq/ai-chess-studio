"""Authoritative chess rules engine and in-memory active game session manager."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import chess
import chess.pgn

PIECE_POINTS = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}


def compute_captured_pieces(board: chess.Board) -> dict[str, Any]:
    """Compute captured pieces from standard starting material and material advantage."""
    starting_counts = {
        chess.QUEEN: 1,
        chess.ROOK: 2,
        chess.BISHOP: 2,
        chess.KNIGHT: 2,
        chess.PAWN: 8,
    }
    captured_by_white: list[str] = []
    captured_by_black: list[str] = []
    white_pts = 0
    black_pts = 0

    for piece_type, start_cnt in starting_counts.items():
        symbol_upper = chess.piece_symbol(piece_type).upper()
        symbol_lower = chess.piece_symbol(piece_type).lower()
        w_on_board = len(board.pieces(piece_type, chess.WHITE))
        b_on_board = len(board.pieces(piece_type, chess.BLACK))
        white_pts += w_on_board * PIECE_POINTS[piece_type]
        black_pts += b_on_board * PIECE_POINTS[piece_type]

        for _ in range(max(0, start_cnt - b_on_board)):
            captured_by_white.append(symbol_lower)
        for _ in range(max(0, start_cnt - w_on_board)):
            captured_by_black.append(symbol_upper)

    return {
        "by_white": captured_by_white,
        "by_black": captured_by_black,
        "white_advantage": white_pts - black_pts,
    }


def board_legal_moves_map(board: chess.Board) -> dict[str, list[dict[str, Any]]]:
    """Group legal moves by origin square for instant UI highlighting."""
    moves_map: dict[str, list[dict[str, Any]]] = {}
    for mv in board.legal_moves:
        from_sq = chess.square_name(mv.from_square)
        to_sq = chess.square_name(mv.to_square)
        moves_map.setdefault(from_sq, []).append(
            {
                "uci": mv.uci(),
                "san": board.san(mv),
                "to": to_sq,
                "promotion": chess.piece_symbol(mv.promotion) if mv.promotion else None,
                "is_capture": board.is_capture(mv),
                "is_castling": board.is_castling(mv),
                "is_en_passant": board.is_en_passant(mv),
            }
        )
    return moves_map


@dataclass
class ChessGameSession:
    """State container for a single chess session."""

    game_uuid: str = field(default_factory=lambda: str(uuid.uuid4()))
    mode: str = "vs_ai"  # vs_ai | local_2p | practice | openings | puzzles
    difficulty: str = "intermediate"
    player_color: str = "white"
    white_name: str = "Player"
    black_name: str = "Stockfish AI"
    user_id: int | None = None
    start_fen: str = chess.STARTING_FEN
    board: chess.Board = field(default_factory=chess.Board)
    move_history: list[dict[str, Any]] = field(default_factory=list)
    redo_stack: list[chess.Move] = field(default_factory=list)
    manual_result: str | None = None
    manual_termination: str | None = None
    manual_winner_color: str | None = None
    created_at_ts: float = field(default_factory=time.time)
    saved_to_db: bool = False
    opening_id: str | None = None
    puzzle_id: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def reset(self, fen: str | None = None) -> None:
        with self.lock:
            self.start_fen = fen or chess.STARTING_FEN
            self.board = chess.Board(self.start_fen)
            self.move_history.clear()
            self.redo_stack.clear()
            self.manual_result = None
            self.manual_termination = None
            self.manual_winner_color = None
            self.created_at_ts = time.time()
            self.saved_to_db = False

    def make_move(self, uci: str) -> dict[str, Any]:
        with self.lock:
            if self._is_finished_unlocked():
                raise ValueError("Game is already finished.")

            try:
                move = chess.Move.from_uci(uci.strip().lower())
            except ValueError as exc:
                raise ValueError(f"Malformed move '{uci}'.") from exc

            if move not in self.board.legal_moves:
                raise ValueError(f"Illegal move '{uci}' for current position.")

            entry = self._push_move_unlocked(move)
            self.redo_stack.clear()
            return entry

    def _push_move_unlocked(self, move: chess.Move) -> dict[str, Any]:
        mover_color = "white" if self.board.turn == chess.WHITE else "black"
        move_number = self.board.fullmove_number
        san = self.board.san(move)
        is_capture = self.board.is_capture(move)
        is_castling = self.board.is_castling(move)
        is_en_passant = self.board.is_en_passant(move)
        captured_piece = None
        if is_capture:
            if is_en_passant:
                captured_piece = "p" if mover_color == "white" else "P"
            else:
                cap = self.board.piece_at(move.to_square)
                if cap:
                    captured_piece = cap.symbol()

        self.board.push(move)
        entry = {
            "ply": len(self.move_history) + 1,
            "move_number": move_number,
            "color": mover_color,
            "uci": move.uci(),
            "san": san,
            "from_square": chess.square_name(move.from_square),
            "to_square": chess.square_name(move.to_square),
            "promotion": chess.piece_symbol(move.promotion) if move.promotion else None,
            "captured": captured_piece,
            "is_capture": is_capture,
            "is_castling": is_castling,
            "is_en_passant": is_en_passant,
            "is_check": self.board.is_check(),
            "is_checkmate": self.board.is_checkmate(),
            "fen_after": self.board.fen(),
        }
        self.move_history.append(entry)
        return entry

    def undo(self, steps: int = 1) -> int:
        with self.lock:
            undone = 0
            # Allow undoing even if game ended naturally or manually? Reset manual end if undoing
            self.manual_result = None
            self.manual_termination = None
            self.manual_winner_color = None
            self.saved_to_db = False

            for _ in range(max(1, steps)):
                if not self.board.move_stack:
                    break
                mv = self.board.pop()
                self.redo_stack.append(mv)
                if self.move_history:
                    self.move_history.pop()
                undone += 1
            return undone

    def redo(self, steps: int = 1) -> int:
        with self.lock:
            redone = 0
            for _ in range(max(1, steps)):
                if not self.redo_stack:
                    break
                mv = self.redo_stack.pop()
                if mv not in self.board.legal_moves:
                    self.redo_stack.clear()
                    break
                self._push_move_unlocked(mv)
                redone += 1
            return redone

    def resign(self, side: str) -> None:
        with self.lock:
            if self._is_finished_unlocked():
                return
            loser = "white" if side == "white" else "black"
            self.manual_winner_color = "black" if loser == "white" else "white"
            self.manual_result = "0-1" if loser == "white" else "1-0"
            self.manual_termination = "resignation"

    def timeout(self, side: str) -> None:
        with self.lock:
            if self._is_finished_unlocked():
                return
            loser = "white" if side == "white" else "black"
            self.manual_winner_color = "black" if loser == "white" else "white"
            self.manual_result = "0-1" if loser == "white" else "1-0"
            self.manual_termination = "timeout"

    def agree_draw(self) -> None:
        with self.lock:
            if self._is_finished_unlocked():
                return
            self.manual_winner_color = None
            self.manual_result = "1/2-1/2"
            self.manual_termination = "agreement"

    def _is_finished_unlocked(self) -> bool:
        return (
            self.manual_result is not None
            or self.board.is_game_over(claim_draw=False)
            or self.board.is_repetition(3)
            or self.board.is_fifty_moves()
        )

    def _game_status_unlocked(self) -> dict[str, Any]:
        if self.manual_result is not None:
            return {
                "is_game_over": True,
                "result": self.manual_result,
                "termination": self.manual_termination or "completed",
                "winner": self.manual_winner_color,
                "in_check": self.board.is_check(),
                "check_square": self._king_square_if_in_check(),
            }

        outcome = self.board.outcome(claim_draw=False)
        if outcome is not None:
            term_map = {
                chess.Termination.CHECKMATE: "checkmate",
                chess.Termination.STALEMATE: "stalemate",
                chess.Termination.INSUFFICIENT_MATERIAL: "insufficient_material",
                chess.Termination.SEVENTYFIVE_MOVES: "fifty_moves",
                chess.Termination.FIVEFOLD_REPETITION: "threefold_repetition",
                chess.Termination.FIFTY_MOVES: "fifty_moves",
                chess.Termination.THREEFOLD_REPETITION: "threefold_repetition",
            }
            winner = None
            if outcome.winner is True:
                winner = "white"
            elif outcome.winner is False:
                winner = "black"
            return {
                "is_game_over": True,
                "result": outcome.result(),
                "termination": term_map.get(outcome.termination, "draw"),
                "winner": winner,
                "in_check": self.board.is_check(),
                "check_square": self._king_square_if_in_check(),
            }

        if self.board.is_repetition(3):
            return {
                "is_game_over": True,
                "result": "1/2-1/2",
                "termination": "threefold_repetition",
                "winner": None,
                "in_check": self.board.is_check(),
                "check_square": self._king_square_if_in_check(),
            }

        if self.board.is_fifty_moves():
            return {
                "is_game_over": True,
                "result": "1/2-1/2",
                "termination": "fifty_moves",
                "winner": None,
                "in_check": self.board.is_check(),
                "check_square": self._king_square_if_in_check(),
            }

        return {
            "is_game_over": False,
            "result": "*",
            "termination": None,
            "winner": None,
            "in_check": self.board.is_check(),
            "check_square": self._king_square_if_in_check(),
        }

    def _king_square_if_in_check(self) -> str | None:
        if not self.board.is_check():
            return None
        sq = self.board.king(self.board.turn)
        return chess.square_name(sq) if sq is not None else None

    def export_pgn(self) -> str:
        with self.lock:
            return self._export_pgn_unlocked()

    def _export_pgn_unlocked(self) -> str:
        game = chess.pgn.Game()
        game.headers["Event"] = f"AI Chess Studio ({self.mode})"
        game.headers["White"] = self.white_name
        game.headers["Black"] = self.black_name
        status = self._game_status_unlocked()
        game.headers["Result"] = status["result"]
        if self.start_fen != chess.STARTING_FEN:
            game.setup(chess.Board(self.start_fen))
        node: chess.pgn.GameNode = game
        for mv in self.board.move_stack:
            node = node.add_variation(mv)
        exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
        return game.accept(exporter)

    def to_dict(self) -> dict[str, Any]:
        with self.lock:
            status = self._game_status_unlocked()
            captured = compute_captured_pieces(self.board)
            last_move = self.move_history[-1] if self.move_history else None
            return {
                "game_uuid": self.game_uuid,
                "mode": self.mode,
                "difficulty": self.difficulty,
                "player_color": self.player_color,
                "white_name": self.white_name,
                "black_name": self.black_name,
                "fen": self.board.fen(),
                "start_fen": self.start_fen,
                "turn": "white" if self.board.turn == chess.WHITE else "black",
                "fullmove_number": self.board.fullmove_number,
                "halfmove_clock": self.board.halfmove_clock,
                "can_undo": len(self.board.move_stack) > 0,
                "can_redo": len(self.redo_stack) > 0,
                "can_claim_threefold": self.board.can_claim_threefold_repetition(),
                "can_claim_fifty_moves": self.board.can_claim_fifty_moves(),
                "move_history": list(self.move_history),
                "moves_uci": [m["uci"] for m in self.move_history],
                "last_move": (
                    {"from": last_move["from_square"], "to": last_move["to_square"]}
                    if last_move
                    else None
                ),
                "legal_moves": {} if status["is_game_over"] else board_legal_moves_map(self.board),
                "captured": captured,
                "pgn": self._export_pgn_unlocked(),
                "opening_id": self.opening_id,
                "puzzle_id": self.puzzle_id,
                **status,
            }


class GameRegistry:
    """Thread-safe store of active ChessGameSession objects."""

    def __init__(self) -> None:
        self._games: dict[str, ChessGameSession] = {}
        self._lock = threading.Lock()

    def create(self, **kwargs: Any) -> ChessGameSession:
        session = ChessGameSession(**kwargs)
        with self._lock:
            self._games[session.game_uuid] = session
        return session

    def get(self, game_uuid: str) -> ChessGameSession | None:
        with self._lock:
            return self._games.get(game_uuid)
