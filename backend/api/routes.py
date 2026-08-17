"""Dashboard API routes (Task C1/C2).

Three data endpoints back every chart in the frontend, all built on top of
Task A2's ``query_engine`` -- no chart queries the database directly:

- ``GET /api/meta`` -- filter panel options (regions, countries, year
  range) and column notes (e.g. Life Expectancy's normalized-index caveat)
  so the frontend never hardcodes dataset facts.
- ``GET /api/data/aggregate`` -- a generic group-by + filter endpoint
  wrapping ``run_filtered_query`` directly. Used both for real
  aggregations (region breakdown, yearly trend) and, by grouping on the
  natural key (Country, Year), to fetch filtered row-level data for charts
  that need individual points (scatter, choropleth, distribution) --
  "mean" over an already-unique group is a passthrough, not a real
  aggregation, so this reuses the one sanctioned data-layer function
  rather than adding a second, parallel "just give me rows" code path.
- ``GET /api/data/correlation`` -- correlation matrix across the numeric
  metrics, computed from filtered row-level data (fetched the same way).
- ``GET /api/data/regression`` -- OLS regression line + 95% confidence
  band for two chosen metrics, via ``scipy.stats``.
"""

from __future__ import annotations

import logging

import numpy as np
from flask import Blueprint, current_app, jsonify, request
from scipy import stats

from api.serializers import dataframe_to_records, metric_alias_map
from data.loader import DEFAULT_TABLE_NAME, inspect_schema
from data.query_engine import RangeFilter, run_filtered_query

logger = logging.getLogger(__name__)

bp = Blueprint("api", __name__, url_prefix="/api")

# The dataset's numeric wellbeing factors -- Year is a calendar identifier,
# not a metric, so it's excluded here (same convention as data.quality).
NUMERIC_METRIC_COLUMNS = (
    "Happiness Score",
    "GDP per Capita",
    "Social Support",
    "Life Expectancy",
    "Freedom",
    "Generosity",
    "Corruption Perception",
)


def _connection():
    """Return a fresh cursor on the shared DuckDB connection for this request.

    The dataset is loaded once at startup (see api/app.py) and that one
    connection is reused for its whole process lifetime -- but Werkzeug's
    dev server handles requests with real thread concurrency, and a
    single DuckDB connection object is not safe to execute concurrent
    queries on directly (observed as intermittent 400s/500s under
    concurrent chart requests during manual testing). ``connection.cursor()``
    hands back an independent ``DuckDBPyConnection`` that shares the same
    in-memory database -- cheap to create, safe to use one per request.
    """
    return current_app.config["DB_CONNECTION"].cursor()


def _parse_list_param(name: str) -> list[str] | None:
    """Parse a comma-separated query param into a list, or None if absent."""
    raw = request.args.get(name)
    if not raw:
        return None
    return [v.strip() for v in raw.split(",") if v.strip()]


def _parse_metrics_param(name: str = "metrics") -> dict[str, str]:
    """Parse ``"Column:agg,Column2:agg2"`` into ``{"Column": "agg", ...}``.

    Raises:
        ValueError: If the parameter is missing or malformed.
    """
    raw = request.args.get(name)
    if not raw:
        raise ValueError("'metrics' query parameter is required, e.g. metrics=Happiness Score:mean")
    metrics: dict[str, str] = {}
    for pair in raw.split(","):
        if ":" not in pair:
            raise ValueError(f"Invalid metrics entry {pair!r}, expected 'Column:agg'")
        column, func = pair.rsplit(":", 1)
        metrics[column.strip()] = func.strip()
    return metrics


def _filters_from_values(
    region: list[str] | None,
    country: list[str] | None,
    year_min: float | str | None,
    year_max: float | str | None,
) -> tuple[dict[str, list], list[RangeFilter]]:
    """Build categorical/range filters from already-parsed values.

    Shared by the query-string-based endpoints below (``_common_filters``)
    and the AI Assistant's JSON-body endpoint (``api/ai_routes.py``), so
    the two request styles (query params vs. JSON) funnel into one place
    rather than duplicating the Region/Country/Year mapping.
    """
    categorical_filters: dict[str, list] = {}
    if region:
        categorical_filters["Region"] = region
    if country:
        categorical_filters["Country"] = country

    range_filters: list[RangeFilter] = []
    if year_min is not None:
        range_filters.append(RangeFilter(column="Year", operator="gte", value=float(year_min)))
    if year_max is not None:
        range_filters.append(RangeFilter(column="Year", operator="lte", value=float(year_max)))

    return categorical_filters, range_filters


def _common_filters() -> tuple[dict[str, list], list[RangeFilter]]:
    """Parse the shared filter query params (region, country, year_min/max).

    These map 1:1 onto the global filter panel: Region and Country
    multi-select become categorical filters, the year range slider
    becomes two range filters.
    """
    return _filters_from_values(
        region=_parse_list_param("region"),
        country=_parse_list_param("country"),
        year_min=request.args.get("year_min"),
        year_max=request.args.get("year_max"),
    )


@bp.route("/meta")
def meta():
    """Filter panel options and column metadata."""
    connection = _connection()
    schema = inspect_schema(connection)

    regions_df = connection.execute(
        f'SELECT DISTINCT "Region" FROM {DEFAULT_TABLE_NAME} WHERE "Region" IS NOT NULL ORDER BY "Region"'
    ).fetchdf()
    countries_df = connection.execute(f'SELECT DISTINCT "Country" FROM {DEFAULT_TABLE_NAME} ORDER BY "Country"').fetchdf()
    year_min, year_max = connection.execute(f'SELECT MIN("Year"), MAX("Year") FROM {DEFAULT_TABLE_NAME}').fetchone()

    column_notes = {col.name: col.note for col in schema.columns if col.note}

    return jsonify(
        {
            "regions": regions_df["Region"].tolist(),
            "countries": countries_df["Country"].tolist(),
            "year_min": int(year_min),
            "year_max": int(year_max),
            "metrics": list(NUMERIC_METRIC_COLUMNS),
            "column_notes": column_notes,
            "row_count": schema.row_count,
        }
    )


@bp.route("/data/aggregate")
def data_aggregate():
    """Generic filtered group-by aggregation, wrapping ``run_filtered_query`` directly.

    Query params:
        group_by: Comma-separated columns, e.g. ``Region`` or ``Country,Year``.
        metrics: Required. Comma-separated ``Column:agg`` pairs, e.g.
            ``Happiness Score:mean,GDP per Capita:mean``.
        region, country: Comma-separated categorical filters.
        year_min, year_max: Numeric range filters on Year.
        order_by, descending, limit: Passed through to the query engine.
    """
    connection = _connection()
    group_by = _parse_list_param("group_by") or []
    try:
        metrics = _parse_metrics_param()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    categorical_filters, range_filters = _common_filters()
    order_by = request.args.get("order_by")
    descending = request.args.get("descending", "true").lower() != "false"
    limit_raw = request.args.get("limit")
    limit = int(limit_raw) if limit_raw else None

    try:
        result = run_filtered_query(
            connection,
            metrics=metrics,
            group_by=group_by,
            categorical_filters=categorical_filters,
            range_filters=range_filters,
            order_by=order_by,
            descending=descending,
            limit=limit,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    records = dataframe_to_records(result.dataframe, rename=metric_alias_map(metrics))
    return jsonify({"records": records, "execution_time_ms": round(result.execution_time_ms, 2)})


@bp.route("/data/correlation")
def data_correlation():
    """Correlation matrix across the numeric metrics, on filtered row-level data."""
    connection = _connection()
    categorical_filters, range_filters = _common_filters()

    # Group by (Country, Year) -- the dataset's natural key -- so each group
    # is already a single row; "mean" is a passthrough that reuses
    # run_filtered_query to fetch filtered row-level data rather than an
    # aggregate.
    metrics = {col: "mean" for col in NUMERIC_METRIC_COLUMNS}
    result = run_filtered_query(
        connection,
        metrics=metrics,
        group_by=["Country", "Year"],
        categorical_filters=categorical_filters,
        range_filters=range_filters,
    )
    df = result.dataframe.rename(columns=metric_alias_map(metrics))

    corr = df[list(NUMERIC_METRIC_COLUMNS)].corr()
    return jsonify(
        {
            "columns": list(NUMERIC_METRIC_COLUMNS),
            "matrix": corr.round(4).values.tolist(),
            "n": len(df),
        }
    )


@bp.route("/data/regression")
def data_regression():
    """OLS regression line + 95% confidence band between two numeric metrics.

    Query params:
        x, y: Numeric metric column names (defaults: GDP per Capita, Happiness Score).
        region, country, year_min, year_max: Same shared filters as other endpoints.
    """
    connection = _connection()
    x_col = request.args.get("x", "GDP per Capita")
    y_col = request.args.get("y", "Happiness Score")
    if x_col not in NUMERIC_METRIC_COLUMNS or y_col not in NUMERIC_METRIC_COLUMNS:
        return jsonify({"error": "x and y must be numeric metric columns"}), 400

    categorical_filters, range_filters = _common_filters()
    metrics = {x_col: "mean", y_col: "mean"}
    result = run_filtered_query(
        connection,
        metrics=metrics,
        group_by=["Country", "Year"],
        categorical_filters=categorical_filters,
        range_filters=range_filters,
    )
    df = result.dataframe.rename(columns=metric_alias_map(metrics)).dropna(subset=[x_col, y_col])

    if len(df) < 3:
        return jsonify({"error": "Not enough data points for regression (need at least 3)."}), 400

    x = df[x_col].to_numpy()
    y = df[y_col].to_numpy()

    regression = stats.linregress(x, y)
    n = len(x)
    dof = n - 2
    residuals = y - (regression.intercept + regression.slope * x)
    residual_std_error = float(np.sqrt(np.sum(residuals**2) / dof))
    x_mean = float(np.mean(x))
    sxx = float(np.sum((x - x_mean) ** 2))
    t_crit = float(stats.t.ppf(0.975, dof))  # 95% confidence

    x_line = np.linspace(float(x.min()), float(x.max()), 50)
    y_line = regression.intercept + regression.slope * x_line
    se_fit = residual_std_error * np.sqrt(1 / n + (x_line - x_mean) ** 2 / sxx)
    margin = t_crit * se_fit

    return jsonify(
        {
            "x_column": x_col,
            "y_column": y_col,
            "slope": round(float(regression.slope), 5),
            "intercept": round(float(regression.intercept), 5),
            "r_value": round(float(regression.rvalue), 5),
            "r_squared": round(float(regression.rvalue) ** 2, 5),
            "p_value": float(regression.pvalue),
            "n": n,
            "points": [{"x": float(xi), "y": float(yi)} for xi, yi in zip(x, y)],
            "line": [
                {"x": float(xl), "y": float(yl), "y_lower": float(yl - m), "y_upper": float(yl + m)}
                for xl, yl, m in zip(x_line, y_line, margin)
            ],
        }
    )
