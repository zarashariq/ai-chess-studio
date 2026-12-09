"""Authentication routes: register, login, logout, and session profile."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request, session

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.get("/me")
def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"authenticated": False, "user": None})
    db = current_app.extensions["db"]
    user = db.get_user_by_id(user_id)
    if not user:
        session.pop("user_id", None)
        return jsonify({"authenticated": False, "user": None})
    return jsonify({"authenticated": True, "user": user})


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    email = (data.get("email") or "").strip() or None

    db = current_app.extensions["db"]
    try:
        user = db.create_user(username=username, password=password, email=email)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    session["user_id"] = user["id"]
    return jsonify({"authenticated": True, "user": user}), 201


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    db = current_app.extensions["db"]
    user = db.authenticate_user(username, password)
    if not user:
        return jsonify({"error": "Invalid username or password."}), 401

    session["user_id"] = user["id"]
    return jsonify({"authenticated": True, "user": user})


@auth_bp.post("/logout")
def logout():
    session.pop("user_id", None)
    return jsonify({"authenticated": False, "user": None})
