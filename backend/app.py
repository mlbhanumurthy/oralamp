from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from config import Config
from db import close_db
from routes.auth import bp as auth_bp
from routes.screenings import bp as screenings_bp
from routes.specialists import bp as specialists_bp
from routes.system import bp as system_bp

STATE_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}


def create_app(overrides=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is not set. Copy backend/.env.example to backend/.env and set it.")

    Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)
    app.teardown_appcontext(close_db)

    for bp in (auth_bp, screenings_bp, specialists_bp, system_bp):
        app.register_blueprint(bp)

    allowed_origins = set(app.config["ALLOWED_ORIGINS"])

    @app.before_request
    def csrf_guard():
        if request.method == "OPTIONS" or not request.path.startswith("/api/"):
            return None
        if request.method in STATE_CHANGING:
            # Browsers never send this header on a cross-site form post, and
            # cross-origin scripts cannot add it without passing CORS preflight.
            if request.headers.get("X-Requested-With") != "ORALAMP":
                return jsonify(error="csrf_header_missing"), 403
            origin = request.headers.get("Origin")
            if origin and origin not in allowed_origins and origin != request.host_url.rstrip("/"):
                return jsonify(error="origin_not_allowed"), 403
        return None

    @app.after_request
    def cors(response):
        origin = request.headers.get("Origin")
        if origin and origin in allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Requested-With"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
            response.headers["Vary"] = "Origin"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    @app.route("/api/<path:_any>", methods=["OPTIONS"])
    def preflight(_any):
        return ("", 204)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_e):
        return jsonify(error="upload_too_large"), 413

    @app.errorhandler(HTTPException)
    def http_error(e):
        if request.path.startswith("/api/"):
            return jsonify(error=e.name.lower().replace(" ", "_")), e.code
        return e

    @app.errorhandler(Exception)
    def server_error(e):
        app.logger.exception("Unhandled error: %s", e)
        return jsonify(error="server_error"), 500

    # Serve the built frontend (npm run build) when it exists.
    dist = Path(app.config["FRONTEND_DIST"])

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def frontend(path):
        if path.startswith("api/"):
            return jsonify(error="not_found"), 404
        if not dist.exists():
            return jsonify(message="ORALAMP API is running. Start the frontend with npm run dev."), 200
        target = dist / path
        if path and target.is_file():
            return send_from_directory(dist, path)
        return send_from_directory(dist, "index.html")

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
