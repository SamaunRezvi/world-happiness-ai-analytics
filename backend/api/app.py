"""Flask application factory for the dashboard API (Task C1).

Loads the cleaned dataset ONCE at process startup into a shared DuckDB
connection stored on the app, so every request pays only for its own
filtered query -- not a CSV reload or a re-run of the cleaning pipeline --
keeping filtered aggregations well under Task A4's 500ms budget.
"""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS

from data.loader import load_dataset
from llm.memory import ConversationMemory

load_dotenv()

logger = logging.getLogger(__name__)


def create_app() -> Flask:
    """Build and configure the Flask app: CORS, dataset load, routes.

    Returns:
        A configured Flask application, ready to run or be served by a WSGI server.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    app = Flask(__name__)

    # Local dev: the frontend (Vite dev server) runs on a different port
    # than this API, so the browser needs CORS to allow cross-origin
    # requests. This is not a production security boundary -- CORS_ORIGINS
    # restricts it to real origin(s) if this is ever deployed publicly;
    # "*" (every origin) is the local-dev default.
    allowed_origins = os.environ.get("CORS_ORIGINS", "*")
    origins = "*" if allowed_origins == "*" else allowed_origins.split(",")
    CORS(app, resources={r"/api/*": {"origins": origins}})

    connection, cleaning_report = load_dataset()
    app.config["DB_CONNECTION"] = connection
    app.config["CLEANING_REPORT"] = cleaning_report
    logger.info("Dataset loaded and cleaned: %d rows", cleaning_report.rows_after)

    # Single process-wide conversation memory (Task B4) -- appropriate for
    # this project's scope (a solo-use local dashboard, not a multi-tenant
    # service); a real multi-user deployment would key memory per
    # session/user instead. Reset via POST /api/ai/reset.
    app.config["CONVERSATION_MEMORY"] = ConversationMemory()

    from api.ai_routes import bp as ai_bp
    from api.anomaly_routes import bp as anomaly_bp
    from api.comparative_routes import bp as comparative_bp
    from api.export_routes import bp as export_bp
    from api.routes import bp as api_bp

    app.register_blueprint(api_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(export_bp)
    app.register_blueprint(comparative_bp)
    app.register_blueprint(anomaly_bp)

    @app.errorhandler(Exception)
    def handle_uncaught_exception(exc: Exception):
        """Log unexpected errors and return a clean JSON 500 instead of a raw traceback."""
        logger.exception("Unhandled exception while serving %s", exc)
        return jsonify({"error": "Internal server error."}), 500

    @app.route("/api/health")
    def health():
        """Liveness check -- confirms the dataset is loaded and queryable."""
        return jsonify({"status": "ok", "rows": cleaning_report.rows_after})

    return app
