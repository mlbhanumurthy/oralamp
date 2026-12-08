import re
import time
from functools import wraps

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from db import execute, query_one

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

LANGUAGES = {"en", "hi", "te"}
EMAIL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.+_-]{0,62}[a-z0-9])?@gmail\.com$")
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")

# Simple in-memory login throttle: 5 failures per email per 10 minutes.
_FAILED = {}
MAX_FAILURES = 5
WINDOW_SECONDS = 600


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify(error="not_authenticated"), 401
        return view(*args, **kwargs)
    return wrapper


def current_user_id():
    return int(session["user_id"])


def _public_user(row):
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "email": row["email"],
        "mobile": row["mobile"],
        "language": row["language"],
        "created_at": str(row["created_at"]),
    }


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def validate_password(pw):
    if not isinstance(pw, str) or len(pw) < 8 or len(pw) > 128:
        return "password_length"
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "password_letters_digits"
    return None


@bp.post("/register")
def register():
    data = _body()
    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    mobile = str(data.get("mobile", "")).strip()
    password = data.get("password", "")
    language = data.get("language", "en")

    errors = {}
    if not 2 <= len(full_name) <= 120:
        errors["full_name"] = "name_required"
    if not EMAIL_RE.match(email):
        errors["email"] = "gmail_required"
    if not MOBILE_RE.match(mobile):
        errors["mobile"] = "mobile_invalid"
    pw_error = validate_password(password)
    if pw_error:
        errors["password"] = pw_error
    if language not in LANGUAGES:
        language = "en"
    if errors:
        return jsonify(error="validation_failed", fields=errors), 400

    if query_one("SELECT id FROM users WHERE email = %s", (email,)):
        return jsonify(error="validation_failed", fields={"email": "email_taken"}), 409

    user_id = execute(
        "INSERT INTO users (full_name, email, mobile, password_hash, language) VALUES (%s, %s, %s, %s, %s)",
        (full_name, email, mobile, generate_password_hash(password), language),
    )
    session.clear()
    session.permanent = True
    session["user_id"] = user_id
    user = query_one("SELECT * FROM users WHERE id = %s", (user_id,))
    return jsonify(user=_public_user(user)), 201


@bp.post("/login")
def login():
    data = _body()
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")

    now = time.time()
    attempts = [t for t in _FAILED.get(email, []) if now - t < WINDOW_SECONDS]
    _FAILED[email] = attempts
    if len(attempts) >= MAX_FAILURES:
        return jsonify(error="too_many_attempts"), 429

    user = query_one("SELECT * FROM users WHERE email = %s", (email,))
    if not user or not isinstance(password, str) or not check_password_hash(user["password_hash"], password):
        attempts.append(now)
        return jsonify(error="invalid_credentials"), 401

    _FAILED.pop(email, None)
    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]
    return jsonify(user=_public_user(user))


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.get("/me")
@login_required
def me():
    user = query_one("SELECT * FROM users WHERE id = %s", (current_user_id(),))
    if not user:
        session.clear()
        return jsonify(error="not_authenticated"), 401
    return jsonify(user=_public_user(user))


@bp.put("/language")
@login_required
def set_language():
    language = _body().get("language")
    if language not in LANGUAGES:
        return jsonify(error="validation_failed", fields={"language": "language_invalid"}), 400
    execute("UPDATE users SET language = %s WHERE id = %s", (language, current_user_id()))
    return jsonify(ok=True, language=language)


@bp.put("/password")
@login_required
def change_password():
    data = _body()
    current = data.get("current_password", "")
    new = data.get("new_password", "")
    user = query_one("SELECT * FROM users WHERE id = %s", (current_user_id(),))
    if not isinstance(current, str) or not check_password_hash(user["password_hash"], current):
        return jsonify(error="validation_failed", fields={"current_password": "current_password_wrong"}), 400
    pw_error = validate_password(new)
    if pw_error:
        return jsonify(error="validation_failed", fields={"new_password": pw_error}), 400
    if current == new:
        return jsonify(error="validation_failed", fields={"new_password": "password_same"}), 400
    execute("UPDATE users SET password_hash = %s WHERE id = %s", (generate_password_hash(new), user["id"]))
    return jsonify(ok=True)
