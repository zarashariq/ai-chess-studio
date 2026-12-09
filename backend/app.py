"""Flask application factory for the AI-Powered Chess Studio."""

from __future__ import annotations

import atexit
from typing import Any

from flask import Flask, jsonify, render_template

from ai.stockfish_engine import StockfishManager
from backend.chess_service import GameRegistry
from backend.config import Config, STATIC_DIR, TEMPLATE_DIR
from backend.database import Database
from backend.routes.analysis import analysis_bp
from backend.routes.auth import auth_bp
from backend.routes.game import game_bp
from backend.routes.learning import learning_bp
from backend.routes.stats import stats_bp


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(TEMPLATE_DIR),
        static_folder=str(STATIC_DIR),
    )
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db = Database(app.config["DATABASE_PATH"])
    engine = StockfishManager(app.config.get("STOCKFISH_PATH"))
    games = GameRegistry()

    app.extensions["db"] = db
    app.extensions["engine"] = engine
    app.extensions["games"] = games

    atexit.register(engine.close)

    app.register_blueprint(auth_bp)
    app.register_blueprint(game_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(learning_bp)
    app.register_blueprint(stats_bp)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify(
            {
                "status": "ok",
                "engine": engine.status(),
            }
        )

    return app
