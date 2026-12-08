import shutil
import threading
import time
from pathlib import Path

from flask import Blueprint, Response, current_app, jsonify, request, send_file

from db import execute, query_all, query_one, transaction
from ml.inference import ModelUnavailable, get_engine
from routes.auth import current_user_id, login_required
from services.reports import build_report
from services.screening_rules import (
    DURATIONS, VIEW_KEYS, check_image, parse_habits, screening_priority,
)

bp = Blueprint("screenings", __name__, url_prefix="/api/screenings")

# Duplicate-request prevention: one submission at a time per user, and a repeated
# client request id returns the screening already created for it.
_in_flight = set()
_in_flight_lock = threading.Lock()
_completed_requests = {}  # (user_id, request_id) -> (screening_id, timestamp)
REQUEST_ID_TTL = 3600


def _upload_dir():
    return Path(current_app.config["UPLOAD_DIR"])


def _serialize(screening, views):
    return {
        "id": screening["id"],
        "created_at": str(screening["created_at"]),
        "lesion_duration": screening["lesion_duration"],
        "habits": [h for h in screening["habits"].split(",") if h],
        "priority": screening["priority"],
        "any_model_flag": bool(screening["any_model_flag"]),
        "classifier_threshold": float(screening["classifier_threshold"]),
        "model_name": screening["model_name"],
        "views": [
            {
                "view_key": v["view_key"],
                "classifier_score": float(v["classifier_score"]),
                "model_flag": bool(v["model_flag"]),
                "image_url": f"/api/screenings/{screening['id']}/views/{v['view_key']}/image",
            }
            for v in sorted(views, key=lambda v: VIEW_KEYS.index(v["view_key"]))
        ],
    }


def _owned_screening(screening_id):
    return query_one(
        "SELECT * FROM screenings WHERE id = %s AND user_id = %s", (screening_id, current_user_id())
    )


@bp.post("")
@login_required
def create_screening():
    user_id = current_user_id()
    request_id = (request.form.get("client_request_id") or "")[:64]

    now = time.time()
    for key, (_sid, ts) in list(_completed_requests.items()):
        if now - ts > REQUEST_ID_TTL:
            _completed_requests.pop(key, None)
    if request_id and (user_id, request_id) in _completed_requests:
        sid = _completed_requests[(user_id, request_id)][0]
        s = _owned_screening(sid)
        if s:
            views = query_all("SELECT * FROM screening_views WHERE screening_id = %s", (sid,))
            return jsonify(screening=_serialize(s, views), duplicate=True), 200

    with _in_flight_lock:
        if user_id in _in_flight:
            return jsonify(error="submission_in_progress"), 409
        _in_flight.add(user_id)
    try:
        return _create_screening(user_id, request_id)
    finally:
        with _in_flight_lock:
            _in_flight.discard(user_id)


def _create_screening(user_id, request_id):
    errors = {}
    duration = request.form.get("lesion_duration", "")
    if duration not in DURATIONS:
        errors["lesion_duration"] = "duration_required"
    habits, habit_error = parse_habits(request.form.getlist("habits"))
    if habit_error:
        errors["habits"] = habit_error

    view_errors, images = {}, {}
    max_bytes = current_app.config["MAX_IMAGE_BYTES"]
    for key in VIEW_KEYS:
        f = request.files.get(key)
        if f is None or not f.filename:
            view_errors[key] = "image_missing"
            continue
        data = f.read(max_bytes + 1)
        fmt, err = check_image(f.filename, data, max_bytes)
        if err:
            view_errors[key] = err
        else:
            images[key] = (data, fmt)
    if view_errors:
        errors["views"] = view_errors
    if errors:
        return jsonify(error="validation_failed", fields=errors), 400

    engine = get_engine(current_app)
    try:
        result = engine.screen([images[k][0] for k in VIEW_KEYS])
    except ModelUnavailable as exc:
        return jsonify(error="model_unavailable", model=exc.info), 503

    if not result["accepted"]:
        rejected = [VIEW_KEYS[i] for i in result["rejected"]]
        return jsonify(error="images_rejected", rejected_views=rejected), 422

    any_flag = any(result["flags"])
    priority = screening_priority(any_flag, duration, habits)

    folder_rel = None
    try:
        with transaction() as cur:
            cur.execute(
                "INSERT INTO screenings (user_id, lesion_duration, habits, priority, any_model_flag, "
                "classifier_threshold, gate_threshold, model_name) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (user_id, duration, ",".join(habits), priority, int(any_flag),
                 round(result["classifier_threshold"], 4), round(result["gate_threshold"], 4),
                 result["model_name"]),
            )
            screening_id = cur.lastrowid
            folder_rel = Path(str(user_id)) / str(screening_id)
            folder = _upload_dir() / folder_rel
            folder.mkdir(parents=True, exist_ok=True)
            for i, key in enumerate(VIEW_KEYS):
                data, fmt = images[key]
                rel = folder_rel / f"{key}.{'jpg' if fmt == 'JPEG' else 'png'}"
                (_upload_dir() / rel).write_bytes(data)
                cur.execute(
                    "INSERT INTO screening_views (screening_id, view_key, image_path, similarity, "
                    "classifier_score, model_flag) VALUES (%s, %s, %s, %s, %s, %s)",
                    (screening_id, key, rel.as_posix(), round(result["similarities"][i], 4),
                     round(result["scores"][i], 4), int(result["flags"][i])),
                )
    except Exception:
        if folder_rel is not None:
            shutil.rmtree(_upload_dir() / folder_rel, ignore_errors=True)
        raise

    if request_id:
        _completed_requests[(user_id, request_id)] = (screening_id, time.time())
    s = _owned_screening(screening_id)
    views = query_all("SELECT * FROM screening_views WHERE screening_id = %s", (screening_id,))
    return jsonify(screening=_serialize(s, views)), 201


@bp.get("")
@login_required
def list_screenings():
    rows = query_all(
        "SELECT s.*, (SELECT COUNT(*) FROM screening_views v WHERE v.screening_id = s.id AND v.model_flag = 1) "
        "AS flagged_views FROM screenings s WHERE s.user_id = %s ORDER BY s.created_at DESC, s.id DESC",
        (current_user_id(),),
    )
    return jsonify(screenings=[{
        "id": r["id"],
        "created_at": str(r["created_at"]),
        "priority": r["priority"],
        "any_model_flag": bool(r["any_model_flag"]),
        "flagged_views": int(r["flagged_views"]),
        "lesion_duration": r["lesion_duration"],
    } for r in rows])


@bp.get("/<int:screening_id>")
@login_required
def get_screening(screening_id):
    s = _owned_screening(screening_id)
    if not s:
        return jsonify(error="not_found"), 404
    views = query_all("SELECT * FROM screening_views WHERE screening_id = %s", (screening_id,))
    return jsonify(screening=_serialize(s, views))


@bp.get("/<int:screening_id>/views/<view_key>/image")
@login_required
def view_image(screening_id, view_key):
    if view_key not in VIEW_KEYS or not _owned_screening(screening_id):
        return jsonify(error="not_found"), 404
    v = query_one(
        "SELECT image_path FROM screening_views WHERE screening_id = %s AND view_key = %s",
        (screening_id, view_key),
    )
    base = _upload_dir().resolve()
    path = (base / v["image_path"]).resolve() if v else None
    if not path or base not in path.parents or not path.is_file():
        return jsonify(error="not_found"), 404
    resp = send_file(path, max_age=0)
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


@bp.get("/<int:screening_id>/report")
@login_required
def report(screening_id):
    s = _owned_screening(screening_id)
    if not s:
        return jsonify(error="not_found"), 404
    views = query_all("SELECT * FROM screening_views WHERE screening_id = %s", (screening_id,))
    views.sort(key=lambda v: VIEW_KEYS.index(v["view_key"]))
    user = query_one("SELECT * FROM users WHERE id = %s", (current_user_id(),))
    pdf = build_report(user, s, views, _upload_dir())
    return Response(pdf, mimetype="application/pdf", headers={
        "Content-Disposition": f'inline; filename="ORALAMP-report-{screening_id}.pdf"',
        "Cache-Control": "private, no-store",
    })


@bp.delete("/<int:screening_id>")
@login_required
def delete_screening(screening_id):
    s = _owned_screening(screening_id)
    if not s:
        return jsonify(error="not_found"), 404
    execute("DELETE FROM screening_views WHERE screening_id = %s", (screening_id,))
    execute("DELETE FROM screenings WHERE id = %s AND user_id = %s", (screening_id, current_user_id()))
    shutil.rmtree(_upload_dir() / str(current_user_id()) / str(screening_id), ignore_errors=True)
    for key, (sid, _ts) in list(_completed_requests.items()):
        if sid == screening_id:
            _completed_requests.pop(key, None)
    return jsonify(ok=True)
