"""Query engine for the World Happiness dataset (Task A2).

Provides three query modes on top of a DuckDB connection:

- ``run_aggregation``: group-by aggregation over one or more metric columns.
- ``run_filtered_query``: categorical/range filtering followed by an
  aggregation.
- ``run_row_level_query``: categorical/range filtering with no
  aggregation -- every column, as-is (Task C3: hands a globally-filtered
  DataFrame into the Task B sandbox).

Every query logs its execution time in milliseconds (Task A4 requires
filtered aggregation under 500ms; this module measures that so it can be
verified and documented).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Literal

import duckdb
import pandas as pd

from data.loader import DEFAULT_TABLE_NAME

logger = logging.getLogger(__name__)

AggregationFunction = Literal["count", "sum", "mean", "min", "max"]

_AGG_SQL = {
    "count": "COUNT",
    "sum": "SUM",
    "mean": "AVG",
    "min": "MIN",
    "max": "MAX",
}

# Comparison operators permitted in range filters, mapped to safe SQL.
_RANGE_OPERATORS = {
    "gt": ">",
    "gte": ">=",
    "lt": "<",
    "lte": "<=",
    "eq": "=",
}


@dataclass
class RangeFilter:
    """A numeric range filter on a single column.

    Example: ``RangeFilter(column="Year", operator="gte", value=2020)``.
    """

    column: str
    operator: Literal["gt", "gte", "lt", "lte", "eq"]
    value: float


@dataclass
class QueryResult:
    """Result of a query, paired with its execution time."""

    dataframe: pd.DataFrame
    execution_time_ms: float
    sql: str


def _quote_identifier(identifier: str) -> str:
    """Double-quote a SQL identifier to safely handle spaces (e.g. column names)."""
    return f'"{identifier}"'


def _build_where_clause(
    categorical_filters: dict[str, list[Any]],
    range_filters: list[RangeFilter],
) -> tuple[str, list[Any]]:
    """Build a parameterized ``WHERE ...`` clause (or ``""``) from filters.

    Shared by ``run_filtered_query`` and ``run_row_level_query`` so the two
    filter styles (categorical ``IN``, numeric range) are only assembled
    in one place.
    """
    where_clauses: list[str] = []
    params: list[Any] = []

    for column, values in categorical_filters.items():
        if not values:
            continue
        placeholders = ", ".join("?" for _ in values)
        where_clauses.append(f"{_quote_identifier(column)} IN ({placeholders})")
        params.extend(values)

    for range_filter in range_filters:
        if range_filter.operator not in _RANGE_OPERATORS:
            raise ValueError(f"Unsupported range operator: {range_filter.operator!r}")
        sql_op = _RANGE_OPERATORS[range_filter.operator]
        where_clauses.append(f"{_quote_identifier(range_filter.column)} {sql_op} ?")
        params.append(range_filter.value)

    if not where_clauses:
        return "", []
    return " WHERE " + " AND ".join(where_clauses), params


def run_aggregation(
    connection: duckdb.DuckDBPyConnection,
    group_by: list[str],
    metrics: dict[str, AggregationFunction],
    table_name: str = DEFAULT_TABLE_NAME,
    order_by: str | None = None,
    descending: bool = True,
    limit: int | None = None,
) -> QueryResult:
    """Run a direct group-by aggregation.

    Args:
        connection: Open DuckDB connection.
        group_by: Columns to group by (e.g. ``["Region", "Year"]``).
        metrics: Mapping of column name -> aggregation function to apply,
            e.g. ``{"Happiness Score": "mean", "Country": "count"}``.
        table_name: Table to query.
        order_by: Optional output alias to sort by (defaults to first metric).
        descending: Sort direction when ``order_by`` is used.
        limit: Optional row limit.

    Returns:
        A ``QueryResult`` with the resulting DataFrame and timing info.

    Raises:
        ValueError: If ``group_by`` and ``metrics`` are both empty, or an
            unsupported aggregation function is requested.
    """
    if not group_by and not metrics:
        raise ValueError("At least one of group_by or metrics must be provided.")

    select_parts = [_quote_identifier(col) for col in group_by]
    metric_aliases: list[str] = []
    for column, func in metrics.items():
        if func not in _AGG_SQL:
            raise ValueError(f"Unsupported aggregation function: {func!r}")
        alias = f"{column.replace(' ', '_').lower()}_{func}"
        select_parts.append(f"{_AGG_SQL[func]}({_quote_identifier(column)}) AS {alias}")
        metric_aliases.append(alias)

    select_clause = ", ".join(select_parts)
    sql = f"SELECT {select_clause} FROM {table_name}"

    if group_by:
        group_clause = ", ".join(_quote_identifier(col) for col in group_by)
        sql += f" GROUP BY {group_clause}"

    sort_target = order_by or (metric_aliases[0] if metric_aliases else None)
    if sort_target:
        sql += f" ORDER BY {sort_target} {'DESC' if descending else 'ASC'}"

    if limit is not None:
        sql += f" LIMIT {int(limit)}"

    return _execute_timed(connection, sql)


def run_filtered_query(
    connection: duckdb.DuckDBPyConnection,
    metrics: dict[str, AggregationFunction],
    group_by: list[str] | None = None,
    categorical_filters: dict[str, list[Any]] | None = None,
    range_filters: list[RangeFilter] | None = None,
    table_name: str = DEFAULT_TABLE_NAME,
    order_by: str | None = None,
    descending: bool = True,
    limit: int | None = None,
) -> QueryResult:
    """Apply categorical/range filters, then run a group-by aggregation.

    Args:
        connection: Open DuckDB connection.
        metrics: Mapping of column name -> aggregation function.
        group_by: Columns to group by after filtering.
        categorical_filters: Mapping of column -> allowed values (SQL ``IN``),
            e.g. ``{"Region": ["Western Europe", "North America"]}``.
        range_filters: List of ``RangeFilter`` for numeric range constraints,
            e.g. ``[RangeFilter("Year", "gte", 2020)]``.
        table_name: Table to query.
        order_by: Optional output alias to sort by (defaults to first metric).
        descending: Sort direction when ``order_by`` is used.
        limit: Optional row limit.

    Returns:
        A ``QueryResult`` with the resulting DataFrame and timing info.

    Raises:
        ValueError: If no metrics are provided or an unsupported aggregation
            function / range operator is requested.
    """
    if not metrics:
        raise ValueError("At least one metric must be provided.")

    group_by = group_by or []
    categorical_filters = categorical_filters or {}
    range_filters = range_filters or []

    select_parts = [_quote_identifier(col) for col in group_by]
    metric_aliases: list[str] = []
    for column, func in metrics.items():
        if func not in _AGG_SQL:
            raise ValueError(f"Unsupported aggregation function: {func!r}")
        alias = f"{column.replace(' ', '_').lower()}_{func}"
        select_parts.append(f"{_AGG_SQL[func]}({_quote_identifier(column)}) AS {alias}")
        metric_aliases.append(alias)

    select_clause = ", ".join(select_parts)
    sql = f"SELECT {select_clause} FROM {table_name}"

    where_clause, params = _build_where_clause(categorical_filters, range_filters)
    sql += where_clause

    if group_by:
        group_clause = ", ".join(_quote_identifier(col) for col in group_by)
        sql += f" GROUP BY {group_clause}"

    sort_target = order_by or (metric_aliases[0] if metric_aliases else None)
    if sort_target:
        sql += f" ORDER BY {sort_target} {'DESC' if descending else 'ASC'}"

    if limit is not None:
        sql += f" LIMIT {int(limit)}"

    return _execute_timed(connection, sql, params)


def run_row_level_query(
    connection: duckdb.DuckDBPyConnection,
    categorical_filters: dict[str, list[Any]] | None = None,
    range_filters: list[RangeFilter] | None = None,
    table_name: str = DEFAULT_TABLE_NAME,
) -> QueryResult:
    """Return filtered rows with no aggregation -- every column, as-is.

    Used to hand a globally-filtered DataFrame into the Task B sandbox
    (Task C3): the AI Assistant tab's natural-language questions should
    respect the same Region/Country/Year filter panel as every chart,
    instead of always running against the unfiltered full table.

    Args:
        connection: Open DuckDB connection.
        categorical_filters: Mapping of column -> allowed values (SQL ``IN``).
        range_filters: List of ``RangeFilter`` for numeric range constraints.
        table_name: Table to query.

    Returns:
        A ``QueryResult`` with the filtered DataFrame (all columns) and timing info.
    """
    where_clause, params = _build_where_clause(categorical_filters or {}, range_filters or [])
    sql = f"SELECT * FROM {table_name}{where_clause}"
    return _execute_timed(connection, sql, params)


def _execute_timed(
    connection: duckdb.DuckDBPyConnection,
    sql: str,
    params: list[Any] | None = None,
) -> QueryResult:
    """Execute a SQL statement against DuckDB and log/return its timing."""
    start = time.perf_counter()
    dataframe = connection.execute(sql, params or []).fetchdf()
    elapsed_ms = (time.perf_counter() - start) * 1000

    logger.info("Query executed in %.2fms: %s", elapsed_ms, sql)

    return QueryResult(dataframe=dataframe, execution_time_ms=elapsed_ms, sql=sql)
