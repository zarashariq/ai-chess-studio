"""Entrypoint for running the AI Chess Studio web application."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    host = os.environ.get("CHESS_HOST", "127.0.0.1")
    port = int(os.environ.get("CHESS_PORT", "5000"))
    debug = os.environ.get("CHESS_DEBUG", "false").lower() in ("1", "true", "yes")
    print(f"Starting AI Chess Studio on http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)
