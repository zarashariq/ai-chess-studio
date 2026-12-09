"""Stockfish UCI chess engine integration with 4 difficulty levels, hints, and position evaluation."""

from __future__ import annotations

import math
import random
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any

import chess


@dataclass(frozen=True)
class DifficultyProfile:
    key: str
    label: str
    elo_approx: int
    skill_level: int
    depth: int
    movetime_ms: int
    multipv: int
    blunder_chance: float
    description: str


DIFFICULTY_PROFILES: dict[str, DifficultyProfile] = {
    "beginner": DifficultyProfile(
        key="beginner",
        label="Beginner",
        elo_approx=800,
        skill_level=1,
        depth=2,
        movetime_ms=80,
        multipv=3,
        blunder_chance=0.30,
        description="Friendly club novice (~800 Elo). Great for learning rules and tactics.",
    ),
    "intermediate": DifficultyProfile(
        key="intermediate",
        label="Intermediate",
        elo_approx=1350,
        skill_level=6,
        depth=6,
        movetime_ms=180,
        multipv=2,
        blunder_chance=0.10,
        description="Solid tactical player (~1350 Elo). Punishes obvious mistakes.",
    ),
    "advanced": DifficultyProfile(
        key="advanced",
        label="Advanced",
        elo_approx=1850,
        skill_level=13,
        depth=11,
        movetime_ms=400,
        multipv=1,
        blunder_chance=0.0,
        description="Strong tournament challenger (~1850 Elo). Sharp positional & tactical play.",
    ),
    "expert": DifficultyProfile(
        key="expert",
        label="Expert",
        elo_approx=2600,
        skill_level=20,
        depth=15,
        movetime_ms=750,
        multipv=1,
        blunder_chance=0.0,
        description="Full-strength Stockfish (~2600+ Elo). Relentless grandmaster calculation.",
    ),
}

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20000,
}

_INFO_RE = re.compile(
    r"(?:^|\s)depth\s+(?P<depth>\d+)"
    r"(?:.*?multipv\s+(?P<multipv>\d+))?"
    r".*?score\s+(?P<score_type>cp|mate)\s+(?P<score_val>-?\d+)"
    r".*?\spv\s+(?P<pv>.+)$"
)


def white_score_to_dict(score_cp: int | None, mate_in: int | None) -> dict[str, Any]:
    """Convert White-perspective centipawns/mate into display score and win probability."""
    if mate_in is not None:
        cp_equiv = 10000 if mate_in > 0 else -10000
        display = f"M{mate_in}" if mate_in > 0 else f"-M{abs(mate_in)}"
        return {
            "score_cp": cp_equiv,
            "mate_in": mate_in,
            "display_score": display,
            "win_prob_white": 100.0 if mate_in > 0 else 0.0,
        }

    cp = score_cp or 0
    clamped = max(-2500, min(2500, cp))
    win_prob = 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * clamped)) - 1.0)
    pawns = cp / 100.0
    display = f"+{pawns:.2f}" if pawns > 0 else f"{pawns:.2f}"
    return {
        "score_cp": cp,
        "mate_in": None,
        "display_score": display,
        "win_prob_white": round(win_prob, 1),
    }


def explain_recommended_move(board: chess.Board, move: chess.Move) -> str:
    """Generate a concise human-readable reason why a suggested move is strong."""
    reasons: list[str] = []
    san = board.san(move)

    if board.is_castling(move):
        reasons.append("tucks your king to safety and activates a rook")
    if board.is_capture(move):
        captured = board.piece_at(move.to_square)
        if captured:
            reasons.append(f"wins material by capturing the {chess.piece_name(captured.piece_type)}")
        elif board.is_en_passant(move):
            reasons.append("captures en passant to open lines")

    test_board = board.copy()
    test_board.push(move)
    if test_board.is_checkmate():
        return f"{san} delivers immediate checkmate!"
    if test_board.is_check():
        reasons.append("puts the opponent's king in check")

    moving_piece = board.piece_at(move.from_square)
    center_squares = {chess.D4, chess.D5, chess.E4, chess.E5}
    if move.to_square in center_squares and moving_piece and moving_piece.piece_type in (
        chess.PAWN,
        chess.KNIGHT,
        chess.BISHOP,
    ):
        reasons.append("fights for central control")

    if move.promotion:
        reasons.append(f"promotes the pawn to a {chess.piece_name(move.promotion)}")

    if moving_piece and moving_piece.piece_type in (chess.KNIGHT, chess.BISHOP):
        back_rank = 0 if board.turn == chess.WHITE else 7
        if chess.square_rank(move.from_square) == back_rank and chess.square_rank(move.to_square) != back_rank:
            reasons.append("develops a minor piece toward active squares")

    if not reasons:
        reasons.append("improves piece coordination and maintains the strongest evaluation")

    joined = " and ".join(reasons[:2])
    return f"Play {san} — it {joined}."


class _SyncUciClient:
    """Lightweight synchronous UCI client over subprocess pipes (Windows/Unix safe)."""

    def __init__(self, binary_path: str) -> None:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(
            [binary_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            creationflags=creationflags,
        )
        self.name = "Stockfish"
        self.options: set[str] = set()
        self._handshake()

    def _send(self, cmd: str) -> None:
        if not self.proc.stdin or self.proc.poll() is not None:
            raise RuntimeError("Stockfish process terminated.")
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def _readline(self) -> str:
        if not self.proc.stdout:
            raise RuntimeError("Stockfish stdout closed.")
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("Stockfish process closed unexpectedly.")
        return line.strip()

    def _handshake(self) -> None:
        self._send("uci")
        while True:
            line = self._readline()
            if line.startswith("id name "):
                self.name = line[8:].strip()
            elif line.startswith("option name "):
                opt_name = line[12:].split(" type ", 1)[0].strip()
                self.options.add(opt_name)
            elif line == "uciok":
                break
        self.isready()

    def isready(self) -> None:
        self._send("isready")
        while True:
            if self._readline() == "readyok":
                return

    def set_option(self, name: str, value: Any) -> None:
        if name in self.options:
            self._send(f"setoption name {name} value {value}")

    def analyse(
        self,
        board: chess.Board,
        *,
        depth: int,
        movetime_ms: int,
        multipv: int = 1,
        skill_level: int = 20,
    ) -> tuple[str | None, dict[int, dict[str, Any]]]:
        self.set_option("UCI_LimitStrength", "false")
        self.set_option("Skill Level", max(0, min(20, skill_level)))
        self.set_option("MultiPV", max(1, multipv))
        self.isready()

        self._send(f"position fen {board.fen()}")
        self._send(f"go depth {depth} movetime {movetime_ms}")

        lines_by_pv: dict[int, dict[str, Any]] = {}
        bestmove_uci: str | None = None

        while True:
            line = self._readline()
            if line.startswith("info ") and " pv " in line and " score " in line:
                m = _INFO_RE.search(line)
                if not m:
                    continue
                pv_idx = int(m.group("multipv") or 1)
                pv_tokens = m.group("pv").strip().split()
                if not pv_tokens:
                    continue

                score_type = m.group("score_type")
                raw_val = int(m.group("score_val"))
                # Convert side-to-move UCI score to White's perspective
                sign = 1 if board.turn == chess.WHITE else -1
                if score_type == "mate":
                    white_mate = raw_val * sign
                    sdata = white_score_to_dict(None, white_mate)
                else:
                    white_cp = raw_val * sign
                    sdata = white_score_to_dict(white_cp, None)

                lines_by_pv[pv_idx] = {
                    "depth": int(m.group("depth")),
                    "pv_uci": pv_tokens,
                    **sdata,
                }
            elif line.startswith("bestmove "):
                parts = line.split()
                if len(parts) >= 2 and parts[1] != "(none)":
                    bestmove_uci = parts[1]
                break

        return bestmove_uci, lines_by_pv

    def quit(self) -> None:
        try:
            if self.proc.poll() is None:
                self._send("quit")
                self.proc.wait(timeout=2)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


class StockfishManager:
    """Thread-safe Stockfish UCI engine manager with graceful lifecycle handling."""

    def __init__(self, binary_path: str | None) -> None:
        self.binary_path = binary_path
        self._lock = threading.Lock()
        self._client: _SyncUciClient | None = None
        self._engine_name: str = "Stockfish"

    def _ensure_engine(self) -> _SyncUciClient | None:
        if not self.binary_path:
            return None
        if self._client is not None and self._client.proc.poll() is None:
            return self._client

        try:
            client = _SyncUciClient(self.binary_path)
            self._client = client
            self._engine_name = client.name
            return self._client
        except Exception:
            self._client = None
            return None

    def close(self) -> None:
        with self._lock:
            if self._client is not None:
                self._client.quit()
                self._client = None

    def status(self) -> dict[str, Any]:
        with self._lock:
            client = self._ensure_engine()
            return {
                "available": client is not None,
                "engine_name": self._engine_name if client else "Python Fallback Evaluator",
                "binary_path": self.binary_path,
                "difficulties": [
                    {
                        "key": p.key,
                        "label": p.label,
                        "elo_approx": p.elo_approx,
                        "description": p.description,
                    }
                    for p in DIFFICULTY_PROFILES.values()
                ],
            }

    def choose_move(self, board: chess.Board, difficulty: str = "intermediate") -> dict[str, Any]:
        """Select the AI's legal move for the given board state and difficulty."""
        if board.is_game_over():
            raise ValueError("Cannot choose move: game is already over.")

        profile = DIFFICULTY_PROFILES.get(difficulty, DIFFICULTY_PROFILES["intermediate"])
        started = time.perf_counter()

        with self._lock:
            client = self._ensure_engine()
            if client is not None:
                try:
                    legal_count = board.legal_moves.count()
                    multipv = min(profile.multipv, legal_count)
                    best_uci, pv_map = client.analyse(
                        board,
                        depth=profile.depth,
                        movetime_ms=profile.movetime_ms,
                        multipv=multipv,
                        skill_level=profile.skill_level,
                    )

                    ordered_lines = [pv_map[k] for k in sorted(pv_map.keys())]
                    chosen = ordered_lines[0] if ordered_lines else None
                    if (
                        len(ordered_lines) > 1
                        and profile.blunder_chance > 0
                        and random.random() < profile.blunder_chance
                    ):
                        chosen = random.choice(ordered_lines[1:])

                    chosen_uci = (chosen["pv_uci"][0] if chosen else best_uci) or ""
                    move = chess.Move.from_uci(chosen_uci)
                    if move not in board.legal_moves:
                        move = chess.Move.from_uci(best_uci) if best_uci else next(iter(board.legal_moves))

                    eval_data = (
                        {
                            "score_cp": chosen["score_cp"],
                            "mate_in": chosen["mate_in"],
                            "display_score": chosen["display_score"],
                            "win_prob_white": chosen["win_prob_white"],
                        }
                        if chosen
                        else {"score_cp": 0, "mate_in": None, "display_score": "0.00", "win_prob_white": 50.0}
                    )
                    elapsed_ms = int((time.perf_counter() - started) * 1000)
                    return {
                        "uci": move.uci(),
                        "san": board.san(move),
                        "from_square": chess.square_name(move.from_square),
                        "to_square": chess.square_name(move.to_square),
                        "promotion": chess.piece_symbol(move.promotion) if move.promotion else None,
                        "difficulty": profile.key,
                        "engine": self._engine_name,
                        "think_time_ms": elapsed_ms,
                        **eval_data,
                    }
                except Exception:
                    if self._client:
                        self._client.quit()
                    self._client = None

        # Fallback heuristic move selection if Stockfish is unavailable
        move = self._fallback_best_move(board)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "uci": move.uci(),
            "san": board.san(move),
            "from_square": chess.square_name(move.from_square),
            "to_square": chess.square_name(move.to_square),
            "promotion": chess.piece_symbol(move.promotion) if move.promotion else None,
            "difficulty": profile.key,
            "engine": "Python Fallback Evaluator",
            "think_time_ms": elapsed_ms,
            "score_cp": 0,
            "mate_in": None,
            "display_score": "0.00",
            "win_prob_white": 50.0,
        }

    def get_hint(self, board: chess.Board) -> dict[str, Any]:
        """Compute a strong hint move + principal variation + human explanation."""
        if board.is_game_over():
            raise ValueError("Game is already over.")

        eval_result = self.evaluate_position(board, depth=13, time_limit=0.45, multipv=2)
        best_uci = eval_result["best_move_uci"]
        best_move = chess.Move.from_uci(best_uci)
        reason = explain_recommended_move(board, best_move)

        return {
            "uci": best_uci,
            "san": eval_result["best_move_san"],
            "from_square": chess.square_name(best_move.from_square),
            "to_square": chess.square_name(best_move.to_square),
            "promotion": chess.piece_symbol(best_move.promotion) if best_move.promotion else None,
            "score_cp": eval_result["score_cp"],
            "mate_in": eval_result["mate_in"],
            "display_score": eval_result["display_score"],
            "win_prob_white": eval_result["win_prob_white"],
            "pv_san": eval_result["top_lines"][0]["pv_san"] if eval_result["top_lines"] else [eval_result["best_move_san"]],
            "reason": reason,
        }

    def evaluate_position(
        self,
        board: chess.Board,
        depth: int = 12,
        time_limit: float = 0.30,
        multipv: int = 1,
    ) -> dict[str, Any]:
        """Evaluate a board position from White's perspective and return top lines."""
        if board.is_game_over():
            outcome = board.outcome()
            if outcome and outcome.winner is True:
                return {
                    "score_cp": 10000,
                    "mate_in": 0,
                    "display_score": "1-0",
                    "win_prob_white": 100.0,
                    "best_move_uci": None,
                    "best_move_san": None,
                    "top_lines": [],
                }
            if outcome and outcome.winner is False:
                return {
                    "score_cp": -10000,
                    "mate_in": 0,
                    "display_score": "0-1",
                    "win_prob_white": 0.0,
                    "best_move_uci": None,
                    "best_move_san": None,
                    "top_lines": [],
                }
            return {
                "score_cp": 0,
                "mate_in": None,
                "display_score": "0.00",
                "win_prob_white": 50.0,
                "best_move_uci": None,
                "best_move_san": None,
                "top_lines": [],
            }

        with self._lock:
            client = self._ensure_engine()
            if client is not None:
                try:
                    legal_count = board.legal_moves.count()
                    mpv = min(max(1, multipv), legal_count)
                    best_uci, pv_map = client.analyse(
                        board,
                        depth=depth,
                        movetime_ms=max(40, int(time_limit * 1000)),
                        multipv=mpv,
                        skill_level=20,
                    )

                    top_lines: list[dict[str, Any]] = []
                    for pv_idx in sorted(pv_map.keys()):
                        info = pv_map[pv_idx]
                        pv_uci = info["pv_uci"]
                        pv_san: list[str] = []
                        temp_board = board.copy()
                        for u in pv_uci[:6]:
                            mv = chess.Move.from_uci(u)
                            if mv not in temp_board.legal_moves:
                                break
                            pv_san.append(temp_board.san(mv))
                            temp_board.push(mv)
                        if not pv_san:
                            continue
                        first_mv = chess.Move.from_uci(pv_uci[0])
                        top_lines.append(
                            {
                                "move_uci": first_mv.uci(),
                                "move_san": board.san(first_mv),
                                "pv_san": pv_san,
                                "score_cp": info["score_cp"],
                                "mate_in": info["mate_in"],
                                "display_score": info["display_score"],
                                "win_prob_white": info["win_prob_white"],
                            }
                        )

                    if top_lines:
                        primary = top_lines[0]
                        return {
                            "score_cp": primary["score_cp"],
                            "mate_in": primary["mate_in"],
                            "display_score": primary["display_score"],
                            "win_prob_white": primary["win_prob_white"],
                            "best_move_uci": primary["move_uci"],
                            "best_move_san": primary["move_san"],
                            "top_lines": top_lines,
                        }
                    if best_uci:
                        mv = chess.Move.from_uci(best_uci)
                        return {
                            "score_cp": 0,
                            "mate_in": None,
                            "display_score": "0.00",
                            "win_prob_white": 50.0,
                            "best_move_uci": mv.uci(),
                            "best_move_san": board.san(mv),
                            "top_lines": [],
                        }
                except Exception:
                    if self._client:
                        self._client.quit()
                    self._client = None

        # Fallback evaluation
        best = self._fallback_best_move(board)
        cp = self._static_material_cp(board)
        sdata = white_score_to_dict(cp, None)
        return {
            **sdata,
            "best_move_uci": best.uci(),
            "best_move_san": board.san(best),
            "top_lines": [
                {
                    "move_uci": best.uci(),
                    "move_san": board.san(best),
                    "pv_san": [board.san(best)],
                    **sdata,
                }
            ],
        }

    @staticmethod
    def _static_material_cp(board: chess.Board) -> int:
        total = 0
        for piece_type, val in PIECE_VALUES.items():
            if piece_type == chess.KING:
                continue
            total += len(board.pieces(piece_type, chess.WHITE)) * val
            total -= len(board.pieces(piece_type, chess.BLACK)) * val
        return total

    def _fallback_best_move(self, board: chess.Board) -> chess.Move:
        """Simple 1-ply capture/check/material fallback when Stockfish binary is absent."""
        best_move = next(iter(board.legal_moves))
        best_score = -10**9 if board.turn == chess.WHITE else 10**9
        for move in board.legal_moves:
            test = board.copy()
            test.push(move)
            if test.is_checkmate():
                return move
            score = self._static_material_cp(test)
            if test.is_check():
                score += 40 if board.turn == chess.WHITE else -40
            if (board.turn == chess.WHITE and score > best_score) or (
                board.turn == chess.BLACK and score < best_score
            ):
                best_score = score
                best_move = move
        return best_move
