from flask import Blueprint, current_app, jsonify

from ml.inference import get_engine
from services.screening_rules import DURATIONS, HABITS, VIEW_KEYS

bp = Blueprint("system", __name__, url_prefix="/api")


@bp.get("/health")
def health():
    return jsonify(ok=True)


@bp.get("/model/status")
def model_status():
    return jsonify(get_engine(current_app).status())


@bp.get("/options")
def options():
    return jsonify(views=VIEW_KEYS, durations=list(DURATIONS), habits=list(HABITS))
