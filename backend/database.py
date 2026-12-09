"""SQLite persistence layer for user accounts, match history, and statistics."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Thread-safe SQLite wrapper using per-operation connections."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_db(self) -> None:
        """Create tables if they do not exist."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    email TEXT UNIQUE,
                    password_hash TEXT NOT NULL,
                    rating INTEGER NOT NULL DEFAULT 1200,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS matches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    game_uuid TEXT UNIQUE NOT NULL,
                    mode TEXT NOT NULL,
                    difficulty TEXT,
                    player_color TEXT NOT NULL DEFAULT 'white',
                    white_name TEXT NOT NULL,
                    black_name TEXT NOT NULL,
                    result TEXT NOT NULL,
                    outcome_for_user TEXT,
                    termination TEXT NOT NULL,
                    pgn TEXT NOT NULL,
                    final_fen TEXT NOT NULL,
                    moves_count INTEGER NOT NULL DEFAULT 0,
                    duration_seconds INTEGER NOT NULL DEFAULT 0,
                    analysis_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS puzzle_attempts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    puzzle_id TEXT NOT NULL,
                    solved INTEGER NOT NULL DEFAULT 0,
                    hints_used INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS opening_progress (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    opening_id TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    attempts INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
                );
                """
            )

    # ------------------------------------------------------------------
    # User accounts
    # ------------------------------------------------------------------
    def create_user(self, username: str, password: str, email: str | None = None) -> dict[str, Any]:
        username = username.strip()
        email = email.strip() if email and email.strip() else None
        if len(username) < 3:
            raise ValueError("Username must be at least 3 characters.")
        if len(password) < 4:
            raise ValueError("Password must be at least 4 characters.")

        password_hash = generate_password_hash(password)
        created_at = _utc_now()
        try:
            with self._connect() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO users (username, email, password_hash, rating, created_at)
                    VALUES (?, ?, ?, 1200, ?)
                    """,
                    (username, email, password_hash, created_at),
                )
                user_id = cur.lastrowid
        except sqlite3.IntegrityError as exc:
            raise ValueError("Username or email already exists.") from exc

        return self.get_user_by_id(user_id)  # type: ignore[return-value]

    def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, username, email, rating, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(username) = LOWER(?)",
                (username.strip(),),
            ).fetchone()
            return dict(row) if row else None

    def authenticate_user(self, username: str, password: str) -> dict[str, Any] | None:
        row = self.get_user_by_username(username)
        if not row:
            return None
        if not check_password_hash(row["password_hash"], password):
            return None
        return {
            "id": row["id"],
            "username": row["username"],
            "email": row["email"],
            "rating": row["rating"],
            "created_at": row["created_at"],
        }

    # ------------------------------------------------------------------
    # Matches & rating updates
    # ------------------------------------------------------------------
    def save_match(
        self,
        *,
        user_id: int | None,
        game_uuid: str,
        mode: str,
        difficulty: str | None,
        player_color: str,
        white_name: str,
        black_name: str,
        result: str,
        outcome_for_user: str | None,
        termination: str,
        pgn: str,
        final_fen: str,
        moves_count: int,
        duration_seconds: int = 0,
    ) -> dict[str, Any]:
        created_at = _utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM matches WHERE game_uuid = ?", (game_uuid,)
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE matches
                    SET result = ?, outcome_for_user = ?, termination = ?, pgn = ?,
                        final_fen = ?, moves_count = ?, duration_seconds = ?
                    WHERE game_uuid = ?
                    """,
                    (
                        result,
                        outcome_for_user,
                        termination,
                        pgn,
                        final_fen,
                        moves_count,
                        duration_seconds,
                        game_uuid,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO matches (
                        user_id, game_uuid, mode, difficulty, player_color,
                        white_name, black_name, result, outcome_for_user,
                        termination, pgn, final_fen, moves_count, duration_seconds, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        game_uuid,
                        mode,
                        difficulty,
                        player_color,
                        white_name,
                        black_name,
                        result,
                        outcome_for_user,
                        termination,
                        pgn,
                        final_fen,
                        moves_count,
                        duration_seconds,
                        created_at,
                    ),
                )

                # Update simple Elo-style rating when logged in and playing vs AI
                if user_id and mode == "vs_ai" and outcome_for_user in ("win", "loss", "draw"):
                    delta = {"win": 16, "draw": 2, "loss": -12}[outcome_for_user]
                    conn.execute(
                        "UPDATE users SET rating = MAX(400, rating + ?) WHERE id = ?",
                        (delta, user_id),
                    )

        return self.get_match(game_uuid)  # type: ignore[return-value]

    def get_match(self, game_uuid: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM matches WHERE game_uuid = ?", (game_uuid,)
            ).fetchone()
            if not row:
                return None
            data = dict(row)
            if data.get("analysis_json"):
                data["analysis"] = json.loads(data["analysis_json"])
            return data

    def save_match_analysis(self, game_uuid: str, analysis: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE matches SET analysis_json = ? WHERE game_uuid = ?",
                (json.dumps(analysis), game_uuid),
            )

    def list_matches(self, user_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if user_id is not None:
                rows = conn.execute(
                    """
                    SELECT id, user_id, game_uuid, mode, difficulty, player_color,
                           white_name, black_name, result, outcome_for_user,
                           termination, moves_count, duration_seconds, created_at,
                           (analysis_json IS NOT NULL) AS has_analysis
                    FROM matches
                    WHERE user_id = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (user_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, user_id, game_uuid, mode, difficulty, player_color,
                           white_name, black_name, result, outcome_for_user,
                           termination, moves_count, duration_seconds, created_at,
                           (analysis_json IS NOT NULL) AS has_analysis
                    FROM matches
                    ORDER BY id DESC LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Learning progress
    # ------------------------------------------------------------------
    def record_puzzle_attempt(self, user_id: int | None, puzzle_id: str, solved: bool, hints_used: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO puzzle_attempts (user_id, puzzle_id, solved, hints_used, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, puzzle_id, 1 if solved else 0, hints_used, _utc_now()),
            )

    def record_opening_progress(self, user_id: int | None, opening_id: str, completed: bool) -> None:
        with self._connect() as conn:
            if user_id is not None:
                existing = conn.execute(
                    "SELECT id, attempts, completed FROM opening_progress WHERE user_id = ? AND opening_id = ?",
                    (user_id, opening_id),
                ).fetchone()
            else:
                existing = conn.execute(
                    "SELECT id, attempts, completed FROM opening_progress WHERE user_id IS NULL AND opening_id = ?",
                    (opening_id,),
                ).fetchone()

            if existing:
                conn.execute(
                    """
                    UPDATE opening_progress
                    SET attempts = ?, completed = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        existing["attempts"] + 1,
                        1 if (existing["completed"] or completed) else 0,
                        _utc_now(),
                        existing["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO opening_progress (user_id, opening_id, completed, attempts, updated_at)
                    VALUES (?, ?, ?, 1, ?)
                    """,
                    (user_id, opening_id, 1 if completed else 0, _utc_now()),
                )

    # ------------------------------------------------------------------
    # Dashboard statistics
    # ------------------------------------------------------------------
    def get_dashboard_stats(self, user_id: int | None = None) -> dict[str, Any]:
        with self._connect() as conn:
            where = "WHERE user_id = ?" if user_id is not None else ""
            params: tuple[Any, ...] = (user_id,) if user_id is not None else ()

            rows = conn.execute(
                f"""
                SELECT mode, difficulty, outcome_for_user, result
                FROM matches {where}
                """,
                params,
            ).fetchall()

            wins = 0
            losses = 0
            draws = 0
            by_difficulty: dict[str, dict[str, int]] = {}
            by_mode: dict[str, int] = {}

            for r in rows:
                mode = r["mode"]
                by_mode[mode] = by_mode.get(mode, 0) + 1
                outcome = r["outcome_for_user"]
                if outcome == "win":
                    wins += 1
                elif outcome == "loss":
                    losses += 1
                elif outcome == "draw":
                    draws += 1

                diff = r["difficulty"]
                if diff:
                    bucket = by_difficulty.setdefault(diff, {"wins": 0, "losses": 0, "draws": 0})
                    if outcome == "win":
                        bucket["wins"] += 1
                    elif outcome == "loss":
                        bucket["losses"] += 1
                    elif outcome == "draw":
                        bucket["draws"] += 1

            decided = wins + losses + draws
            win_rate = round((wins / decided) * 100, 1) if decided > 0 else 0.0

            puzzle_row = conn.execute(
                f"SELECT COUNT(DISTINCT puzzle_id) AS solved_count FROM puzzle_attempts {'WHERE user_id = ? AND solved = 1' if user_id is not None else 'WHERE solved = 1'}",
                params,
            ).fetchone()
            opening_row = conn.execute(
                f"SELECT COUNT(DISTINCT opening_id) AS completed_count FROM opening_progress {'WHERE user_id = ? AND completed = 1' if user_id is not None else 'WHERE completed = 1'}",
                params,
            ).fetchone()

            rating = 1200
            if user_id is not None:
                user_row = conn.execute("SELECT rating FROM users WHERE id = ?", (user_id,)).fetchone()
                if user_row:
                    rating = user_row["rating"]

        return {
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "total_games": len(rows),
            "decided_games": decided,
            "win_rate": win_rate,
            "rating": rating,
            "by_difficulty": by_difficulty,
            "by_mode": by_mode,
            "puzzles_solved": puzzle_row["solved_count"] if puzzle_row else 0,
            "openings_completed": opening_row["completed_count"] if opening_row else 0,
            "recent_matches": self.list_matches(user_id=user_id, limit=15),
        }
