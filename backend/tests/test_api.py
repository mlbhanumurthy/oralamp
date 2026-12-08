"""API tests. Run from backend/:  python -m pytest tests -q

Uses an in-memory SQLite stand-in for MySQL and a scripted engine in place of the TensorFlow model.
Both are injected only here; the application itself has no fallback model.
"""
import io
import re
import sqlite3
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from services.screening_rules import VIEW_KEYS  # noqa: E402

SCHEMA = """
CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
  mobile TEXT NOT NULL, password_hash TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'en',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE screenings (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, lesion_duration TEXT NOT NULL,
  habits TEXT NOT NULL DEFAULT '', priority TEXT NOT NULL, any_model_flag INTEGER NOT NULL DEFAULT 0,
  classifier_threshold REAL NOT NULL, gate_threshold REAL NOT NULL, model_name TEXT NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE screening_views (id INTEGER PRIMARY KEY AUTOINCREMENT, screening_id INTEGER NOT NULL, view_key TEXT NOT NULL,
  image_path TEXT NOT NULL, similarity REAL NOT NULL, classifier_score REAL NOT NULL, model_flag INTEGER NOT NULL);
CREATE TABLE specialists (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, specialty TEXT, facility TEXT, address TEXT,
  city TEXT, phone TEXT, latitude REAL, longitude REAL, verified INTEGER DEFAULT 0, verification_source TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
"""


class _Cursor:
    def __init__(self, conn):
        self._c = conn.cursor()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self._c.close()

    def execute(self, sql, params=()):
        self._c.execute(re.sub(r"%s", "?", sql), tuple(params))

    def fetchone(self):
        row = self._c.fetchone()
        return dict(row) if row else None

    def fetchall(self):
        return [dict(r) for r in self._c.fetchall()]

    @property
    def lastrowid(self):
        return self._c.lastrowid


class _Conn:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self):
        return _Cursor(self._conn)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        pass


class ScriptedEngine:
    """Test double: returns whatever the test sets in .next."""

    def __init__(self):
        self.available = True
        self.next = None
        self.calls = 0

    def status(self):
        return {"available": self.available}

    def screen(self, images):
        from ml.inference import ModelUnavailable

        self.calls += 1
        if not self.available:
            raise ModelUnavailable({"reason": "missing_files", "missing": ["x"]})
        return self.next


def accepted(flags):
    return {"accepted": True, "similarities": [0.95] * 7, "scores": [0.9 if f else 0.1 for f in flags],
            "flags": flags, "classifier_threshold": 0.5, "gate_threshold": 0.8,
            "model_name": "Hybrid_ConvNeXt_EfficientNetV2_Attention"}


@pytest.fixture()
def env(tmp_path):
    raw = sqlite3.connect(":memory:", check_same_thread=False)
    raw.row_factory = sqlite3.Row
    raw.executescript(SCHEMA)
    engine = ScriptedEngine()
    app = create_app({
        "TESTING": True, "SECRET_KEY": "test", "DB_FACTORY": lambda: _Conn(raw),
        "UPLOAD_DIR": tmp_path / "uploads", "INFERENCE_ENGINE": engine,
        "FRONTEND_DIST": tmp_path / "nodist",
    })
    client = app.test_client()
    client.environ_base["HTTP_X_REQUESTED_WITH"] = "ORALAMP"
    return app, client, engine, raw


def jpeg(color=(200, 80, 80), size=(320, 320)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


def register(client, email="asha@gmail.com"):
    return client.post("/api/auth/register", json={
        "full_name": "Asha Rao", "email": email, "mobile": "9876543210", "password": "secret123"})


def form(duration="lt_2w", habits=("none",), images=None, request_id=None):
    data = {"lesion_duration": duration, "habits": list(habits)}
    for k in VIEW_KEYS:
        data[k] = (io.BytesIO(images.get(k, jpeg()) if images else jpeg()), f"{k}.jpg")
    if request_id:
        data["client_request_id"] = request_id
    return data


def test_register_validation_and_login(env):
    _, c, _, _ = env
    r = c.post("/api/auth/register", json={"full_name": "A", "email": "a@yahoo.com", "mobile": "123",
                                            "password": "short"})
    assert r.status_code == 400
    assert set(r.get_json()["fields"]) == {"full_name", "email", "mobile", "password"}
    assert register(c).status_code == 201
    assert register(c).status_code == 409
    c.post("/api/auth/logout")
    assert c.get("/api/auth/me").status_code == 401
    assert c.post("/api/auth/login", json={"email": "asha@gmail.com", "password": "wrong123"}).status_code == 401
    r = c.post("/api/auth/login", json={"email": "ASHA@gmail.com", "password": "secret123"})
    assert r.status_code == 200 and r.get_json()["user"]["full_name"] == "Asha Rao"


def test_csrf_header_required(env):
    app, _, _, _ = env
    bare = app.test_client()
    assert bare.post("/api/auth/login", json={}).status_code == 403


def test_language_and_password(env):
    _, c, _, _ = env
    register(c)
    assert c.put("/api/auth/language", json={"language": "te"}).get_json()["language"] == "te"
    assert c.put("/api/auth/language", json={"language": "fr"}).status_code == 400
    assert c.put("/api/auth/password", json={"current_password": "nope", "new_password": "newpass99"}).status_code == 400
    assert c.put("/api/auth/password", json={"current_password": "secret123", "new_password": "newpass99"}).status_code == 200
    c.post("/api/auth/logout")
    assert c.post("/api/auth/login", json={"email": "asha@gmail.com", "password": "newpass99"}).status_code == 200


def test_screening_requires_all_inputs(env):
    _, c, engine, _ = env
    register(c)
    data = form(duration="", habits=())
    data.pop("palate")
    data["left_cheek"] = (io.BytesIO(b"not an image"), "left_cheek.jpg")
    data["tongue_top"] = (io.BytesIO(jpeg(size=(100, 100))), "tongue_top.jpg")
    data["tongue_under"] = (io.BytesIO(jpeg()), "tongue_under.gif")
    r = c.post("/api/screenings", data=data, content_type="multipart/form-data")
    body = r.get_json()
    assert r.status_code == 400
    assert body["fields"]["lesion_duration"] == "duration_required"
    assert body["fields"]["habits"] == "habits_required"
    assert body["fields"]["views"] == {"palate": "image_missing", "left_cheek": "image_type",
                                       "tongue_top": "image_too_small", "tongue_under": "image_type"}
    assert engine.calls == 0


def test_none_habit_is_exclusive(env):
    _, c, _, _ = env
    register(c)
    r = c.post("/api/screenings", data=form(habits=("none", "smoking")), content_type="multipart/form-data")
    assert r.get_json()["fields"]["habits"] == "habits_none_exclusive"


def test_model_unavailable_means_no_prediction(env):
    _, c, engine, raw = env
    register(c)
    engine.available = False
    r = c.post("/api/screenings", data=form(), content_type="multipart/form-data")
    assert r.status_code == 503 and r.get_json()["error"] == "model_unavailable"
    assert raw.execute("SELECT COUNT(*) FROM screenings").fetchone()[0] == 0


def test_gate_rejection_saves_nothing(env):
    _, c, engine, raw = env
    register(c)
    engine.next = {"accepted": False, "rejected": [2, 6], "similarities": [0.9] * 7, "gate_threshold": 0.8}
    r = c.post("/api/screenings", data=form(), content_type="multipart/form-data")
    assert r.status_code == 422
    assert r.get_json()["rejected_views"] == ["left_cheek", "palate"]
    assert raw.execute("SELECT COUNT(*) FROM screenings").fetchone()[0] == 0


@pytest.mark.parametrize("flags,duration,habits,expected", [
    ([False] * 7, "lt_2w", ("none",), "routine"),
    ([False] * 7, "lt_2w", ("smoking", "alcohol"), "elevated"),
    ([False] * 7, "gt_3w", ("none",), "high"),
    ([True] + [False] * 6, "none", ("none",), "high"),
])
def test_priority_rule(env, flags, duration, habits, expected):
    _, c, engine, _ = env
    register(c)
    engine.next = accepted(flags)
    r = c.post("/api/screenings", data=form(duration, habits), content_type="multipart/form-data")
    assert r.status_code == 201
    s = r.get_json()["screening"]
    assert s["priority"] == expected
    assert [v["view_key"] for v in s["views"]] == VIEW_KEYS


def test_history_report_image_delete_and_ownership(env):
    app, c, engine, _ = env
    register(c)
    engine.next = accepted([False, True] + [False] * 5)
    sid = c.post("/api/screenings", data=form("2_3w", ("gutka_pan_masala",)),
                 content_type="multipart/form-data").get_json()["screening"]["id"]

    hist = c.get("/api/screenings").get_json()["screenings"]
    assert hist[0]["id"] == sid and hist[0]["flagged_views"] == 1 and hist[0]["priority"] == "high"
    img = c.get(f"/api/screenings/{sid}/views/left_cheek/image")
    assert img.status_code == 200 and img.data[:3] == b"\xff\xd8\xff"
    pdf = c.get(f"/api/screenings/{sid}/report")
    assert pdf.status_code == 200 and pdf.data[:4] == b"%PDF"

    other = app.test_client()
    other.environ_base["HTTP_X_REQUESTED_WITH"] = "ORALAMP"
    register(other, "ravi@gmail.com")
    assert other.get(f"/api/screenings/{sid}").status_code == 404
    assert other.get(f"/api/screenings/{sid}/report").status_code == 404
    assert other.get(f"/api/screenings/{sid}/views/left_cheek/image").status_code == 404
    assert other.delete(f"/api/screenings/{sid}").status_code == 404

    assert c.delete(f"/api/screenings/{sid}").status_code == 200
    assert c.get("/api/screenings").get_json()["screenings"] == []
    assert not (Path(app.config["UPLOAD_DIR"]) / "1" / str(sid)).exists()


def test_duplicate_request_id_returns_same_screening(env):
    _, c, engine, raw = env
    register(c)
    engine.next = accepted([False] * 7)
    a = c.post("/api/screenings", data=form(request_id="abc"), content_type="multipart/form-data")
    b = c.post("/api/screenings", data=form(request_id="abc"), content_type="multipart/form-data")
    assert a.status_code == 201 and b.status_code == 200 and b.get_json()["duplicate"] is True
    assert a.get_json()["screening"]["id"] == b.get_json()["screening"]["id"]
    assert raw.execute("SELECT COUNT(*) FROM screenings").fetchone()[0] == 1


def test_specialists_only_verified_and_sorted(env):
    _, c, _, raw = env
    register(c)
    raw.executemany(
        "INSERT INTO specialists (name, specialty, facility, address, city, phone, latitude, longitude, verified) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        [("Far", "OM", "F", "a", "c", None, 16.60, 80.70, 1),
         ("Near", "OM", "F", "a", "c", None, 16.51, 80.65, 1),
         ("Hidden", "OM", "F", "a", "c", None, 16.51, 80.65, 0),
         ("TooFar", "OM", "F", "a", "c", None, 28.6, 77.2, 1)])
    raw.commit()
    r = c.get("/api/specialists?lat=16.5062&lng=80.6480")
    names = [s["name"] for s in r.get_json()["specialists"]]
    assert names == ["Near", "Far"]
    assert c.get("/api/specialists").status_code == 400


def test_real_engine_reports_missing_files(tmp_path):
    from ml.inference import InferenceEngine
    st = InferenceEngine(tmp_path).status()
    assert st["available"] is False and st["reason"] == "missing_files"


def test_real_engine_rejects_threshold_for_another_model(tmp_path, monkeypatch):
    import json

    import keras

    from ml.inference import EXPECTED_MODEL_NAME, InferenceEngine, ModelUnavailable

    monkeypatch.delenv("HYBRID_MODEL_CHECKPOINT", raising=False)
    monkeypatch.delenv("HYBRID_MODEL_THRESHOLD_FILE", raising=False)
    monkeypatch.delenv("HYBRID_GATE_CONFIG", raising=False)

    (tmp_path / "hybrid_convnext_effv2_attention_BEST.keras").touch()
    (tmp_path / "hybrid_convnext_effv2_attention_gate.json").touch()
    (tmp_path / "hybrid_convnext_effv2_attention_gate_reference.npy").touch()
    (tmp_path / "hybrid_convnext_effv2_attention_threshold.json").write_text(json.dumps({
        "threshold": 0.5,
        "model_name": "Hybrid_Attention_MobileNetV2_EfficientNetB0",
        "parameters": 123,
        "class_mapping": {"Cancer": 1, "Non-Cancer": 0},
    }), encoding="utf-8")

    class Model:
        name = EXPECTED_MODEL_NAME

        @staticmethod
        def count_params():
            return 123

    monkeypatch.setattr(keras.models, "load_model", lambda *args, **kwargs: Model())
    engine = InferenceEngine(tmp_path)
    with pytest.raises(ModelUnavailable, match="load_failed") as exc:
        engine._ensure_loaded()
    assert "threshold file does not identify the expected model" in exc.value.info["detail"]
