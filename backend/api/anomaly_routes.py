"""Anomaly Detection routes (Task D2).

A thin HTTP wrapper around ``llm.anomaly.detect_anomalies`` -- all the
real work (IQR bounds, flagged rows, LLM explanations) lives there so
this module is just request parsing and response shaping.
"""

from __future__ import annotations

import logging

from flask import Blueprint, current_app, jsonify, request

from data.quality import NUMERIC_METRIC_COLUMNS
from llm.anomaly import detect_anomalies
from llm.provider import LLMProviderError, get_provider

logger = logging.getLogger(__name__)

bp = Blueprint("anomaly", __name__, url_prefix="/api/anomaly")


def _connection():
    """Return a fresh cursor on the shared DuckDB connection for this request."""
    return current_app.config["DB_CONNECTION"].cursor()


@bp.route("", methods=["GET"])
def anomaly_scan():
    """Scan one numeric metric for IQR outliers, with LLM explanations for the top N.

    Query params:
        column: The numeric metric to scan (one of ``NUMERIC_METRIC_COLUMNS``).
    """
    column = request.args.get("column", "").strip()
    if column not in NUMERIC_METRIC_COLUMNS:
        return jsonify({"error": f"'column' must be one of {list(NUMERIC_METRIC_COLUMNS)}."}), 400

    try:
        provider = get_provider()
    except LLMProviderError as exc:
        return jsonify({"error": str(exc)}), 503

    result = detect_anomalies(_connection(), provider, column)
    return jsonify(result.to_dict())
