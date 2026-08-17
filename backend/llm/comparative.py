"""Comparative Analysis (Task D1): interactive two-group comparison.

Extends Task B3's insight-generation pattern -- a real, curated
aggregation rendered as a deterministic table, then an LLM narrative over
that table (``llm.insights``) -- to a user-parameterized comparison
instead of a fixed preset. Task B3's ``trend_comparison_analysis`` is a
single hardcoded comparison (Nordic countries vs. South Asia); this
module generalizes the same idea so the Advanced tab's UI can let the
user pick *any* two subsets of the dataset (two regions, or the same
scope across two year ranges, or both at once) and get the same
real-data-then-narrative treatment.

Reuses, rather than duplicates:

- ``data.query_engine.run_row_level_query`` (Task C3) to fetch each
  group's filtered rows -- the same function the AI Assistant tab uses
  to respect the dashboard's filter panel.
- ``llm.insights.generate_narrative`` for the actual LLM call -- the same
  validate-don't-crash pattern (Task B5) as every other narrative in this
  project, just with a comparison-specific system prompt.

No parallel LLM path: the only LLM call this module makes goes through
``llm.provider.LLMProvider`` via ``generate_narrative``, identical to
Task B's pipeline and B3's presets.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

import duckdb
import pandas as pd

from data.loader import DEFAULT_TABLE_NAME
from data.quality import NUMERIC_METRIC_COLUMNS
from data.query_engine import RangeFilter, run_row_level_query
from llm.insights import generate_narrative
from llm.provider import LLMProvider

logger = logging.getLogger(__name__)

COMPARISON_MAX_TOKENS = 512

_COMPARISON_SYSTEM_PROMPT = """You are a data analyst writing the commentary \
section of a comparative report. You will be given two group labels (with \
their observation counts) and a Markdown table of real, already-computed \
mean values and percentage differences across several wellbeing factors. \
Write 3-5 sentences of Markdown narrative that:

- Refers to each group by its actual given label (e.g. "Western Europe" or \
"2015-2019") -- never write the literal words "Group A" or "Group B".
- Names the 1-3 biggest differences first -- don't restate every row.
- Explains what the pattern might plausibly mean in plain, analytical language.
- Does NOT repeat the table or invent numbers not present in it.
- Does NOT mention "the table", "the data provided", or similar meta-references \
-- write as if presenting findings directly.
"""


@dataclass
class GroupSpec:
    """One side of a comparison: an optional region and/or year range filter."""

    label: str
    region: str | None = None
    year_min: int | None = None
    year_max: int | None = None


@dataclass
class MetricComparison:
    """One metric's values for both groups, and their percentage difference."""

    metric: str
    group_a_mean: float | None
    group_b_mean: float | None
    pct_diff: float | None
    """(group_b_mean - group_a_mean) / abs(group_a_mean) * 100 -- None if
    group_a_mean is 0/None or group_b_mean is None (can't be computed)."""

    def to_dict(self) -> dict:
        return {
            "metric": self.metric,
            "group_a_mean": self.group_a_mean,
            "group_b_mean": self.group_b_mean,
            "pct_diff": self.pct_diff,
        }


@dataclass
class ComparisonResult:
    """Full result of a two-group comparison: per-metric stats + narrative."""

    group_a_label: str
    group_b_label: str
    group_a_n: int
    group_b_n: int
    metrics: list[MetricComparison] = field(default_factory=list)
    table_markdown: str = ""
    narrative: str | None = None
    error: str | None = None
    elapsed_seconds: float = 0.0

    def to_dict(self) -> dict:
        return {
            "group_a_label": self.group_a_label,
            "group_b_label": self.group_b_label,
            "group_a_n": self.group_a_n,
            "group_b_n": self.group_b_n,
            "metrics": [m.to_dict() for m in self.metrics],
            "table_markdown": self.table_markdown,
            "narrative": self.narrative,
            "error": self.error,
            "elapsed_seconds": round(self.elapsed_seconds, 2),
        }


def _group_dataframe(
    connection: duckdb.DuckDBPyConnection,
    spec: GroupSpec,
    table_name: str,
) -> pd.DataFrame:
    """Fetch one group's filtered rows via the shared row-level query (Task C3)."""
    categorical_filters = {"Region": [spec.region]} if spec.region else {}
    range_filters: list[RangeFilter] = []
    if spec.year_min is not None:
        range_filters.append(RangeFilter(column="Year", operator="gte", value=float(spec.year_min)))
    if spec.year_max is not None:
        range_filters.append(RangeFilter(column="Year", operator="lte", value=float(spec.year_max)))
    return run_row_level_query(connection, categorical_filters, range_filters, table_name=table_name).dataframe


def compare_groups(
    connection: duckdb.DuckDBPyConnection,
    provider: LLMProvider,
    group_a: GroupSpec,
    group_b: GroupSpec,
    table_name: str = DEFAULT_TABLE_NAME,
) -> ComparisonResult:
    """Compare two user-defined subsets across every numeric wellbeing metric.

    Args:
        connection: Open DuckDB connection containing the cleaned dataset.
        provider: Configured LLM provider for the narrative.
        group_a: First group's filter spec + label.
        group_b: Second group's filter spec + label.
        table_name: Table to query.

    Returns:
        A ``ComparisonResult`` with per-metric means/percentage
        differences, a deterministic Markdown table, and an LLM narrative
        (or ``error`` if either group is empty or the LLM call failed).
    """
    start = time.perf_counter()
    df_a = _group_dataframe(connection, group_a, table_name)
    df_b = _group_dataframe(connection, group_b, table_name)

    metrics: list[MetricComparison] = []
    table_lines = [f"| Metric | {group_a.label} | {group_b.label} | % Diff |", "|---|---|---|---|"]
    for column in NUMERIC_METRIC_COLUMNS:
        raw_mean_a = df_a[column].mean() if not df_a.empty else None
        raw_mean_b = df_b[column].mean() if not df_b.empty else None
        mean_a = None if raw_mean_a is None or pd.isna(raw_mean_a) else round(float(raw_mean_a), 4)
        mean_b = None if raw_mean_b is None or pd.isna(raw_mean_b) else round(float(raw_mean_b), 4)

        pct_diff = None
        if mean_a not in (None, 0) and mean_b is not None:
            pct_diff = round((mean_b - mean_a) / abs(mean_a) * 100, 2)

        metrics.append(MetricComparison(metric=column, group_a_mean=mean_a, group_b_mean=mean_b, pct_diff=pct_diff))
        table_lines.append(
            f"| {column} | {mean_a if mean_a is not None else '-'} | {mean_b if mean_b is not None else '-'} "
            f"| {f'{pct_diff:+.1f}%' if pct_diff is not None else '-'} |"
        )
    table_markdown = "\n".join(table_lines)

    narrative: str | None = None
    error: str | None = None
    if df_a.empty or df_b.empty:
        error = "One or both groups have no matching rows for the current selection."
        logger.warning(
            "Comparative analysis: empty group(s) -- %s (n=%d) vs %s (n=%d)",
            group_a.label, len(df_a), group_b.label, len(df_b),
        )
    else:
        user_message = (
            f"Group A: {group_a.label} (n={len(df_a)} country-year observations)\n"
            f"Group B: {group_b.label} (n={len(df_b)} country-year observations)\n\n"
            f"{table_markdown}"
        )
        narrative, error = generate_narrative(provider, _COMPARISON_SYSTEM_PROMPT, user_message, max_tokens=COMPARISON_MAX_TOKENS)

    return ComparisonResult(
        group_a_label=group_a.label,
        group_b_label=group_b.label,
        group_a_n=len(df_a),
        group_b_n=len(df_b),
        metrics=metrics,
        table_markdown=table_markdown,
        narrative=narrative,
        error=error,
        elapsed_seconds=time.perf_counter() - start,
    )
