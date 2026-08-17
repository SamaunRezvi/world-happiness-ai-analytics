"""AI Assistant routes (Task C3): NL query -> pipeline -> chart selection.

Wraps Task B's 3-phase pipeline (``llm.pipeline.run_pipeline``) plus Task
C3's chart-type auto-selection and one-sentence caption, so the frontend's
AI Assistant tab is a single POST per question.

The AI Assistant respects the same global filter panel state as every
other tab (Task C1's "affects all views" requirement, which previously
only reached the 6 dashboard charts): the natural-language question runs
against the currently filtered subset of the dataset via
``data.query_engine.run_row_level_query``, not always the full table.

Conversation memory (Task B4) is a single process-wide ``ConversationMemory``
instance (see ``api/app.py``) -- an appropriate scope for this project (a
solo-use local dashboard, not a multi-tenant service); a real multi-user
deployment would key memory per session/user instead.
"""

from __future__ import annotations

import logging

from flask import Blueprint, current_app, jsonify, request

from api.routes import _filters_from_values
from api.serializers import dataframe_to_records
from data.query_engine import run_row_level_query
from llm.chart_selection import generate_chart_caption, normalize_result_to_dataframe, select_chart_type
from llm.pipeline import run_pipeline
from llm.provider import LLMProviderError, get_provider

logger = logging.getLogger(__name__)

bp = Blueprint("ai", __name__, url_prefix="/api/ai")


def _connection():
    """Return a fresh cursor on the shared DuckDB connection for this request.

    Same rationale as ``api/routes.py``'s ``_connection`` -- a single
    DuckDB connection object is not safe for concurrent query execution.
    """
    return current_app.config["DB_CONNECTION"].cursor()


def _empty_chart() -> dict:
    """The ``chart`` payload shape for a result with nothing chartable (a bare scalar)."""
    return {
        "chart_type": "none",
        "x_column": None,
        "y_column": None,
        "series_column": None,
        "columns": [],
        "records": [],
        "caption": None,
        "caption_error": None,
    }


@bp.route("/query", methods=["POST"])
def ai_query():
    """Run one natural-language question through the pipeline and select a chart.

    Request body (JSON): ``{"question": str, "region": [str], "country":
    [str], "year_min": number, "year_max": number}`` -- filters are
    optional and mirror the dashboard's global filter panel state.

    Never returns a 5xx for an LLM-side failure (Task B5's "don't crash"
    policy carries through here): pipeline errors come back as a 200 with
    an ``error``/``formatting_error`` field for the frontend to display.
    """
    body = request.get_json(silent=True) or {}
    question = (body.get("question") or "").strip()
    if not question:
        return jsonify({"error": "'question' is required."}), 400

    connection = _connection()
    categorical_filters, range_filters = _filters_from_values(
        region=body.get("region"),
        country=body.get("country"),
        year_min=body.get("year_min"),
        year_max=body.get("year_max"),
    )
    filtered = run_row_level_query(connection, categorical_filters, range_filters)

    try:
        provider = get_provider()
    except LLMProviderError as exc:
        return jsonify({"error": str(exc)}), 503

    memory = current_app.config["CONVERSATION_MEMORY"]
    result = run_pipeline(question, provider, connection, memory=memory, dataframe=filtered.dataframe)

    payload = result.to_dict()
    payload["chart"] = None

    if result.sandbox_result.success:
        chart_df = normalize_result_to_dataframe(result.sandbox_result.result)
        if chart_df is None:
            payload["chart"] = _empty_chart()
        else:
            selection = select_chart_type(chart_df)
            caption, caption_error = (None, None)
            if selection.chart_type in ("bar", "line", "scatter"):
                caption, caption_error = generate_chart_caption(provider, question, selection, chart_df)
            payload["chart"] = {
                "chart_type": selection.chart_type,
                "x_column": selection.x_column,
                "y_column": selection.y_column,
                "series_column": selection.series_column,
                "columns": [str(c) for c in chart_df.columns],
                "records": dataframe_to_records(chart_df),
                "caption": caption,
                "caption_error": caption_error,
            }

        if result.formatted_answer:
            memory.add(question, result.formatted_answer)

    return jsonify(payload)


@bp.route("/reset", methods=["POST"])
def ai_reset():
    """Clear the conversation memory (Task B4's session reset)."""
    memory = current_app.config["CONVERSATION_MEMORY"]
    memory.reset()
    return jsonify({"status": "reset"})
