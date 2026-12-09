"""Post-game AI analyzer: move classification, centipawn evaluation, explanations, and coaching."""

from __future__ import annotations

import io
import math
from typing import Any

import chess
import chess.pgn

from ai.stockfish_engine import StockfishManager, explain_recommended_move

PIECE_MATERIAL = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}


def _win_prob_from_cp(cp: int) -> float:
    clamped = max(-2000, min(2000, cp))
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * clamped)) - 1.0)


def _classify_move(
    cp_loss: int,
    played_uci: str,
    best_uci: str | None,
    before_mate: int | None,
    after_mate: int | None,
    mover_is_white: bool,
) -> str:
    # Missed forced mate or walked into forced mate
    if before_mate is not None:
        mover_had_mate = (before_mate > 0) if mover_is_white else (before_mate < 0)
        mover_still_has_mate = (
            after_mate is not None and ((after_mate > 0) if mover_is_white else (after_mate < 0))
        )
        if mover_had_mate and not mover_still_has_mate:
            return "blunder"

    if after_mate is not None:
        opponent_has_mate = (after_mate < 0) if mover_is_white else (after_mate > 0)
        had_opp_mate_before = (
            before_mate is not None and ((before_mate < 0) if mover_is_white else (before_mate > 0))
        )
        if opponent_has_mate and not had_opp_mate_before:
            return "blunder"

    if best_uci and played_uci == best_uci and cp_loss <= 10:
        return "excellent"
    if cp_loss <= 12:
        return "excellent"
    if cp_loss <= 38:
        return "good"
    if cp_loss <= 95:
        return "inaccuracy"
    if cp_loss <= 200:
        return "mistake"
    return "blunder"


def _find_newly_hanging_piece(board_after: chess.Board, mover: chess.Color) -> str | None:
    """Return description if mover left a non-pawn piece attacked and undefended (or attacked by lesser piece)."""
    opponent = not mover
    best_target: tuple[int, str] | None = None
    for sq in chess.SQUARES:
        piece = board_after.piece_at(sq)
        if not piece or piece.color != mover or piece.piece_type == chess.KING:
            continue
        attackers = board_after.attackers(opponent, sq)
        if not attackers:
            continue
        defenders = board_after.attackers(mover, sq)
        val = PIECE_MATERIAL.get(piece.piece_type, 1)
        if not defenders and val >= 3:
            if not best_target or val > best_target[0]:
                best_target = (val, f"{chess.piece_name(piece.piece_type)} on {chess.square_name(sq)}")
        else:
            # Attacked by a lower-value piece
            for att_sq in attackers:
                att_piece = board_after.piece_at(att_sq)
                if att_piece and PIECE_MATERIAL.get(att_piece.piece_type, 1) < val:
                    if not best_target or val > best_target[0]:
                        best_target = (val, f"{chess.piece_name(piece.piece_type)} on {chess.square_name(sq)}")
    return best_target[1] if best_target else None


def _explain_move_quality(
    board_before: chess.Board,
    move: chess.Move,
    board_after: chess.Board,
    classification: str,
    cp_loss: int,
    best_move_uci: str | None,
    best_move_san: str | None,
    after_mate: int | None,
    mover_is_white: bool,
) -> tuple[str, list[str]]:
    """Produce a natural-language explanation and tactical tags for why the move is good or bad."""
    tags: list[str] = []
    san = board_before.san(move)
    mover = board_before.turn

    if board_after.is_checkmate():
        tags.append("checkmate")
        return f"{san} is a winning checkmate!", tags

    if classification in ("excellent", "good"):
        if board_before.is_castling(move):
            tags.append("king_safety")
            return f"{san} secures your king by castling and brings the rook toward the center.", tags
        if board_before.is_capture(move) and cp_loss <= 15:
            tags.append("tactics")
            return f"{san} cleanly wins material or resolves tension in your favor.", tags
        if board_after.is_check():
            tags.append("initiative")
            return f"{san} keeps the initiative with a strong check while maintaining the evaluation.", tags
        if classification == "excellent":
            return f"{san} is the engine's top choice, maximizing piece activity and control.", tags
        return f"{san} is a solid, principled move (only {cp_loss} cp behind the top engine line).", tags

    # Inaccuracy / Mistake / Blunder explanation
    reasons: list[str] = []
    hanging = _find_newly_hanging_piece(board_after, mover)
    if hanging:
        tags.append("hanging_piece")
        reasons.append(f"leaves your {hanging} vulnerable to capture")

    if after_mate is not None:
        opp_mate = (after_mate < 0) if mover_is_white else (after_mate > 0)
        if opp_mate:
            tags.append("king_safety")
            reasons.append(f"allows a forced checkmate in {abs(after_mate)}")

    if best_move_uci and best_move_uci != move.uci():
        best_mv = chess.Move.from_uci(best_move_uci)
        if board_before.is_capture(best_mv):
            cap = board_before.piece_at(best_mv.to_square)
            if cap:
                tags.append("missed_tactic")
                reasons.append(f"misses capturing the {chess.piece_name(cap.piece_type)} with {best_move_san}")
        else:
            b_after = board_before.copy()
            b_after.push(best_mv)
            if b_after.is_checkmate():
                tags.append("missed_mate")
                reasons.append(f"misses forced checkmate with {best_move_san}")

    if not reasons:
        pawns_lost = cp_loss / 100.0
        reasons.append(f"loses roughly {pawns_lost:.1f} pawns of advantage compared to {best_move_san or 'the best line'}")

    alt_hint = ""
    if best_move_uci and best_move_uci != move.uci():
        best_mv = chess.Move.from_uci(best_move_uci)
        alt_hint = f" Better was {explain_recommended_move(board_before, best_mv)}"

    return f"{san} ({classification}) { ' and '.join(reasons) }.{alt_hint}", tags


def analyze_game(
    engine_manager: StockfishManager,
    *,
    pgn_str: str | None = None,
    moves_uci: list[str] | None = None,
    start_fen: str = chess.STARTING_FEN,
    player_color: str = "white",
) -> dict[str, Any]:
    """Analyze a completed or ongoing game ply-by-ply using Stockfish."""
    moves: list[chess.Move] = []
    board = chess.Board(start_fen)

    if moves_uci:
        for uci in moves_uci:
            mv = chess.Move.from_uci(uci)
            if mv not in board.legal_moves:
                raise ValueError(f"Illegal move in sequence: {uci}")
            moves.append(mv)
            board.push(mv)
    elif pgn_str:
        game = chess.pgn.read_game(io.StringIO(pgn_str))
        if not game:
            raise ValueError("Invalid PGN provided.")
        board = game.board()
        start_fen = board.fen()
        for mv in game.mainline_moves():
            moves.append(mv)
    else:
        raise ValueError("Provide either pgn or moves_uci for analysis.")

    if not moves:
        return {
            "total_plies": 0,
            "moves": [],
            "summary": {
                "white": {"accuracy": 100.0, "excellent": 0, "good": 0, "inaccuracy": 0, "mistake": 0, "blunder": 0, "avg_cp_loss": 0},
                "black": {"accuracy": 100.0, "excellent": 0, "good": 0, "inaccuracy": 0, "mistake": 0, "blunder": 0, "avg_cp_loss": 0},
            },
            "phases": {},
            "improvement_suggestions": ["Play a few moves first to generate a full AI coaching report."],
        }

    # Replay and evaluate
    replay = chess.Board(start_fen)
    ply_results: list[dict[str, Any]] = []
    eval_cache = engine_manager.evaluate_position(replay, depth=10, time_limit=0.12, multipv=1)

    counts = {
        "white": {"excellent": 0, "good": 0, "inaccuracy": 0, "mistake": 0, "blunder": 0, "cp_losses": [], "wp_losses": [], "tags": []},
        "black": {"excellent": 0, "good": 0, "inaccuracy": 0, "mistake": 0, "blunder": 0, "cp_losses": [], "wp_losses": [], "tags": []},
    }
    phase_losses = {"opening": [], "middlegame": [], "endgame": []}

    for idx, mv in enumerate(moves, start=1):
        mover_is_white = replay.turn == chess.WHITE
        side_key = "white" if mover_is_white else "black"
        san = replay.san(mv)
        move_number = replay.fullmove_number

        before_eval = eval_cache
        before_cp = before_eval["score_cp"]
        before_mate = before_eval["mate_in"]
        best_uci = before_eval["best_move_uci"]
        best_san = before_eval["best_move_san"]

        board_before = replay.copy()
        replay.push(mv)

        after_eval = engine_manager.evaluate_position(replay, depth=10, time_limit=0.12, multipv=1)
        eval_cache = after_eval
        after_cp = after_eval["score_cp"]
        after_mate = after_eval["mate_in"]

        # Centipawn loss from the mover's perspective
        if mover_is_white:
            raw_loss = before_cp - after_cp
            wp_before = _win_prob_from_cp(before_cp)
            wp_after = _win_prob_from_cp(after_cp)
        else:
            raw_loss = after_cp - before_cp
            wp_before = 100.0 - _win_prob_from_cp(before_cp)
            wp_after = 100.0 - _win_prob_from_cp(after_cp)

        cp_loss = max(0, min(1500, raw_loss))
        wp_loss = max(0.0, wp_before - wp_after)

        classification = _classify_move(
            cp_loss=cp_loss,
            played_uci=mv.uci(),
            best_uci=best_uci,
            before_mate=before_mate,
            after_mate=after_mate,
            mover_is_white=mover_is_white,
        )

        explanation, tags = _explain_move_quality(
            board_before=board_before,
            move=mv,
            board_after=replay,
            classification=classification,
            cp_loss=cp_loss,
            best_move_uci=best_uci,
            best_move_san=best_san,
            after_mate=after_mate,
            mover_is_white=mover_is_white,
        )

        counts[side_key][classification] += 1
        counts[side_key]["cp_losses"].append(cp_loss)
        counts[side_key]["wp_losses"].append(wp_loss)
        counts[side_key]["tags"].extend(tags)

        if idx <= 16:
            phase_losses["opening"].append(cp_loss)
        elif idx <= 44:
            phase_losses["middlegame"].append(cp_loss)
        else:
            phase_losses["endgame"].append(cp_loss)

        ply_results.append(
            {
                "ply": idx,
                "move_number": move_number,
                "color": side_key,
                "uci": mv.uci(),
                "san": san,
                "fen_after": replay.fen(),
                "score_cp": after_cp,
                "mate_in": after_mate,
                "display_score": after_eval["display_score"],
                "win_prob_white": after_eval["win_prob_white"],
                "cp_loss": cp_loss,
                "classification": classification,
                "best_move_uci": best_uci,
                "best_move_san": best_san,
                "explanation": explanation,
                "tags": tags,
            }
        )

    summary = {}
    for side in ("white", "black"):
        c = counts[side]
        n = len(c["cp_losses"])
        avg_cp_loss = round(sum(c["cp_losses"]) / n, 1) if n else 0.0
        avg_wp_loss = sum(c["wp_losses"]) / n if n else 0.0
        # Accuracy formula inspired by Lichess accuracy curve
        accuracy = max(0.0, min(100.0, round(103.1668 * math.exp(-0.04354 * avg_wp_loss) - 3.1669, 1)))
        summary[side] = {
            "accuracy": accuracy,
            "excellent": c["excellent"],
            "good": c["good"],
            "inaccuracy": c["inaccuracy"],
            "mistake": c["mistake"],
            "blunder": c["blunder"],
            "avg_cp_loss": avg_cp_loss,
        }

    phases = {
        phase: round(sum(vals) / len(vals), 1) if vals else None
        for phase, vals in phase_losses.items()
    }

    focus_side = "black" if player_color == "black" else "white"
    suggestions = _build_improvement_suggestions(
        summary[focus_side], counts[focus_side]["tags"], phases, ply_results, focus_side
    )

    return {
        "total_plies": len(ply_results),
        "player_color": focus_side,
        "moves": ply_results,
        "summary": summary,
        "phases": phases,
        "improvement_suggestions": suggestions,
    }


def _build_improvement_suggestions(
    side_summary: dict[str, Any],
    tags: list[str],
    phases: dict[str, float | None],
    ply_results: list[dict[str, Any]],
    focus_side: str,
) -> list[str]:
    suggestions: list[str] = []

    if side_summary["blunder"] > 0:
        suggestions.append(
            f"You had {side_summary['blunder']} blunder(s) as {focus_side.title()}. Before committing to a move, do a quick blunder check: look for undefended pieces and opponent checks/captures."
        )

    if "hanging_piece" in tags:
        suggestions.append(
            "Multiple errors involved leaving pieces undefended or attacked by lesser pieces. Practice counting attackers vs defenders before every exchange."
        )

    if "missed_tactic" in tags or "missed_mate" in tags:
        suggestions.append(
            "You missed forcing tactical shots or captures. Spend 5–10 minutes in Puzzle Mode focusing on checks, captures, and forcing threats."
        )

    if "king_safety" in tags:
        suggestions.append(
            "King safety became critical in this game. Prioritize castling within the first 10 moves and avoid pushing pawns in front of your castled king unnecessarily."
        )

    if phases.get("opening") is not None and phases["opening"] > 45:
        suggestions.append(
            f"Your opening average centipawn loss was {phases['opening']} cp. Try Opening Learning Mode to build reliable early development patterns."
        )

    if phases.get("endgame") is not None and phases["endgame"] > 60:
        suggestions.append(
            f"Your endgame precision slipped ({phases['endgame']} avg cp loss). Activate your king early in the endgame and push passed pawns with rook support."
        )

    if not suggestions:
        if side_summary["accuracy"] >= 85:
            suggestions.append(
                f"Impressive {side_summary['accuracy']}% accuracy! Challenge a higher Stockfish difficulty level to test your calculation under pressure."
            )
        else:
            suggestions.append(
                "Review the turning-point moves marked as Mistakes/Inaccuracies above and compare your candidate moves against Stockfish's top lines."
            )

    return suggestions[:5]
