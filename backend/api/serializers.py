"""JSON serialization helpers for the dashboard API."""

from __future__ import annotations

import json

import pandas as pd


def dataframe_to_records(df: pd.DataFrame, rename: dict[str, str] | None = None) -> list[dict]:
    """Convert a DataFrame to JSON-safe records.

    Round-trips through pandas' own ``to_json`` rather than
    ``df.to_dict(orient="records")`` + ``jsonify`` -- Python's ``json``
    module encodes ``float("nan")`` as the bare literal ``NaN``, which is
    not valid JSON and browsers' ``JSON.parse`` rejects it. Pandas'
    ``to_json`` correctly emits ``null`` instead.

    Args:
        df: The DataFrame to serialize.
        rename: Optional column rename map applied before serialization
            (e.g. query_engine's generated aliases back to real column names).

    Returns:
        A list of JSON-safe dicts, one per row.
    """
    if rename:
        df = df.rename(columns=rename)
    return json.loads(df.to_json(orient="records"))


def metric_alias_map(metrics: dict[str, str]) -> dict[str, str]:
    """Map query_engine's generated aliases back to the original column name.

    ``run_aggregation``/``run_filtered_query`` name each output column
    ``f"{col.replace(' ', '_').lower()}_{func}"`` (e.g. ``"Happiness Score"``
    + ``"mean"`` -> ``"happiness_score_mean"``). The frontend wants the
    real column name back.

    Args:
        metrics: The same ``{column: aggregation_function}`` mapping passed
            to the query.

    Returns:
        A dict mapping each generated alias to its original column name.
    """
    return {f"{column.replace(' ', '_').lower()}_{func}": column for column, func in metrics.items()}
