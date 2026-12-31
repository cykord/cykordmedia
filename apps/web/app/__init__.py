import json
import os
from collections.abc import Mapping
from uuid import uuid4

from flask import Flask, Response, g, jsonify, request
from sqlalchemy import create_engine
from werkzeug.exceptions import HTTPException

from .config import database_url
from .identity import identity
from .providers import configure
from .rate_limit import install as install_rate_limits


def create_app(env: Mapping[str, str] | None = None) -> Flask:
    settings = os.environ if env is None else env
    secret = settings.get("SECRET_KEY", "")
    if len(secret.strip()) < 32:
        raise ValueError("SECRET_KEY must contain at least 32 characters")
    app = Flask(__name__, static_folder=None)
    app.register_blueprint(identity)
    configure(app, settings)
    app.config.update(
        SECRET_KEY=secret,
        TESTING=settings.get("APP_ENV") == "test",
        SESSION_COOKIE_SECURE=True,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    # Keep the single staging worker within the shared PostgreSQL budget.
    pool = {"pool_size": 4, "max_overflow": 0} if settings.get("APP_ENV") == "staging" else {}
    app.extensions["engine"] = create_engine(
        database_url(settings), pool_pre_ping=True, hide_parameters=True, **pool
    )

    @app.before_request
    def identify() -> None:
        g.request_id = str(uuid4())

    install_rate_limits(app, settings)

    @app.after_request
    def record(response: Response) -> Response:
        response.headers["X-Request-ID"] = g.request_id
        response.headers["Cache-Control"] = "no-store"
        app.logger.info(
            json.dumps(
                {
                    "request_id": g.request_id,
                    "status": response.status_code,
                    "route": str(request.url_rule or "unmatched"),
                    "method": request.method,
                }
            )
        )
        return response

    @app.errorhandler(Exception)
    def error(exc: Exception) -> Response:
        if isinstance(exc, HTTPException):
            response = exc.get_response()
            message = exc.name
        else:
            response = Response(status=500)
            message = "Internal Server Error"
            app.logger.error(json.dumps({"request_id": g.request_id, "event": "request_failed"}))
        response.data = app.json.dumps(
            {
                "error": {
                    "code": f"http_{response.status_code}",
                    "message": message,
                    "request_id": g.request_id,
                }
            }
        )
        response.content_type = "application/json"
        return response

    @app.get("/api/v1/health")
    def health() -> Response:
        return jsonify(status="ok")

    app.logger.setLevel("INFO")
    return app
