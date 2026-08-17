"""Comparative Analysis routes (Task D1).

A thin HTTP wrapper around ``llm.comparative.compare_groups`` -- all the
real work (filtering, aggregation, LLM narrative) lives there so this
module is just request parsing and response shaping, consistent with
every other route module in this API.
"""

from __future__ import annotations

import logging

from flask import Blueprint, current_app, jsonify, request

from llm.comparative import GroupSpec, compare_groups
from llm.provider import LLMProviderError, get_provider

logger = logging.getLogger(__name__)

bp = Blueprint("comparative", __name__, url_prefix="/api/comparative")


def _connection():
    """Return a fresh cursor on the shared DuckDB connection for this request."""
    return current_app.config["DB_CONNECTION"].cursor()


def _group_spec_from_dict(data: dict, default_label: str) -> GroupSpec:
    return GroupSpec(
        label=(data.get("label") or default_label).strip() or default_label,
        region=data.get("region") or None,
        year_min=data.get("year_min"),
        year_max=data.get("year_max"),
    )


@bp.route("", methods=["POST"])
def comparative_analysis():
    """Compare two user-defined subsets (Region and/or year range each).

    Request body (JSON): ``{"group_a": {"label": str, "region": str|null,
    "year_min": number|null, "year_max": number|null}, "group_b": {...}}``.
    A group with no region and no year range compares against the full
    dataset for that side.
    """
    body = request.get_json(silent=True) or {}
    group_a_data = body.get("group_a")
    group_b_data = body.get("group_b")
    if not group_a_data or not group_b_data:
        return jsonify({"error": "'group_a' and 'group_b' are both required."}), 400

    group_a = _group_spec_from_dict(group_a_data, "Group A")
    group_b = _group_spec_from_dict(group_b_data, "Group B")

    try:
        provider = get_provider()
    except LLMProviderError as exc:
        return jsonify({"error": str(exc)}), 503

    result = compare_groups(_connection(), provider, group_a, group_b)
    return jsonify(result.to_dict())
