"""Application configuration and Stockfish binary auto-discovery."""

import glob
import os
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
TEMPLATE_DIR = FRONTEND_DIR / "templates"
STATIC_DIR = FRONTEND_DIR / "static"
DATA_DIR = BASE_DIR / "data"


def find_stockfish_binary() -> str | None:
    """Locate the Stockfish UCI executable on Windows, macOS, or Linux."""
    env_path = os.environ.get("STOCKFISH_PATH")
    if env_path and os.path.isfile(env_path):
        return env_path

    # Check local project bin directory
    local_bin = BASE_DIR / "ai" / "bin"
    if local_bin.is_dir():
        for candidate in local_bin.glob("*stockfish*"):
            if candidate.is_file():
                return str(candidate)

    # Check PATH
    for name in ("stockfish", "stockfish.exe", "stockfish-windows-x86-64-avx2.exe"):
        found = shutil.which(name)
        if found:
            return found

    # Check Windows WinGet installation folder
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    if local_appdata:
        patterns = [
            os.path.join(local_appdata, "Microsoft", "WinGet", "Packages", "Stockfish*", "**", "*stockfish*.exe"),
            os.path.join(local_appdata, "Microsoft", "WinGet", "Links", "*stockfish*.exe"),
        ]
        for pattern in patterns:
            matches = glob.glob(pattern, recursive=True)
            if matches:
                return matches[0]

    # Common Unix paths
    for unix_path in (
        "/usr/games/stockfish",
        "/usr/local/bin/stockfish",
        "/usr/bin/stockfish",
        "/opt/homebrew/bin/stockfish",
    ):
        if os.path.isfile(unix_path):
            return unix_path

    return None


class Config:
    """Default Flask configuration."""

    SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "ai-chess-studio-dev-secret-key")
    DATABASE_PATH = os.environ.get("CHESS_DB_PATH", str(DATA_DIR / "chess.db"))
    STOCKFISH_PATH = find_stockfish_binary()
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
