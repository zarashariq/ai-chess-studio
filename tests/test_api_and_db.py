"""End-to-end Flask API and SQLite persistence tests."""

import pytest

from backend.app import create_app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_chess.db"
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "SECRET_KEY": "test-secret",
        }
    )
    with app.test_client() as c:
        yield c
    app.extensions["engine"].close()


def test_health_and_index(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"Grandmaster AI" in res.data

    health = client.get("/api/health").get_json()
    assert health["status"] == "ok"
    assert health["engine"]["available"] is True


def test_auth_register_login_logout(client):
    reg = client.post(
        "/api/auth/register",
        json={"username": "kasparov", "password": "secret", "email": "gk@chess.test"},
    )
    assert reg.status_code == 201
    assert reg.get_json()["user"]["username"] == "kasparov"

    me = client.get("/api/auth/me").get_json()
    assert me["authenticated"] is True

    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").get_json()["authenticated"] is False

    login = client.post("/api/auth/login", json={"username": "kasparov", "password": "secret"})
    assert login.status_code == 200
    assert login.get_json()["user"]["username"] == "kasparov"


def test_full_game_flow_and_dashboard_persistence(client):
    # Register user so rating & user-scoped stats are tested
    client.post("/api/auth/register", json={"username": "alice", "password": "pass"})

    # Create game vs AI
    created = client.post(
        "/api/game/new",
        json={"mode": "vs_ai", "difficulty": "beginner", "player_color": "white"},
    ).get_json()["game"]
    game_uuid = created["game_uuid"]

    # Play e4
    mv_res = client.post(f"/api/game/{game_uuid}/move", json={"uci": "e2e4"}).get_json()
    assert mv_res["move"]["san"] == "e4"

    # AI replies
    ai_res = client.post(f"/api/game/{game_uuid}/ai-move", json={}).get_json()
    assert len(ai_res["game"]["move_history"]) == 2

    # Hint
    hint_res = client.post(f"/api/game/{game_uuid}/hint").get_json()
    assert hint_res["hint"]["uci"]

    # Undo 2 plies & Redo 2 plies
    undo_res = client.post(f"/api/game/{game_uuid}/undo", json={"steps": 2}).get_json()
    assert len(undo_res["game"]["move_history"]) == 0
    redo_res = client.post(f"/api/game/{game_uuid}/redo", json={"steps": 2}).get_json()
    assert len(redo_res["game"]["move_history"]) == 2

    # Resign to trigger persistence to SQLite
    resign_res = client.post(f"/api/game/{game_uuid}/resign", json={"side": "white"}).get_json()
    assert resign_res["game"]["is_game_over"] is True
    assert resign_res["game"]["result"] == "0-1"

    # Check Dashboard stats updated
    stats = client.get("/api/stats/dashboard").get_json()["stats"]
    assert stats["losses"] == 1
    assert stats["total_games"] == 1
    assert len(stats["recent_matches"]) == 1

    # Analyze completed game by UUID and ensure it caches in SQLite
    analysis_res = client.post("/api/analysis/game", json={"game_uuid": game_uuid}).get_json()
    assert analysis_res["analysis"]["total_plies"] == 2
    assert len(analysis_res["analysis"]["improvement_suggestions"]) >= 1


def test_learning_endpoints(client):
    openings = client.get("/api/learning/openings").get_json()["openings"]
    assert len(openings) >= 8

    puzzles = client.get("/api/learning/puzzles").get_json()["puzzles"]
    assert len(puzzles) >= 10

    assert client.post(f"/api/learning/openings/{openings[0]['id']}/progress", json={"completed": True}).status_code == 200
    assert client.post(f"/api/learning/puzzles/{puzzles[0]['id']}/attempt", json={"solved": True, "hints_used": 0}).status_code == 200

    stats = client.get("/api/stats/dashboard").get_json()["stats"]
    assert stats["puzzles_solved"] == 1
    assert stats["openings_completed"] == 1
