"""Chart-type auto-selection for NL query results (Task C3).

Given the DataFrame a sandboxed pandas execution produced (Task B2), pick
a chart type from its *shape* -- column count, dtypes, and whether a Year
column is present -- rather than asking the LLM to decide, since the
result's shape already determines which encodings are even meaningful
(you cannot draw a scatter plot from one categorical + one numeric
column). This keeps chart selection deterministic and free of an extra
LLM round-trip; only the one-sentence caption below is LLM-generated.

Decision order (a stronger, more specific signal wins over a weaker/more
general one when a result could match more than one rule):

1. A ``Year`` column present, with a numeric metric alongside it -> line.
   Checked first: a time trend is the more informative reading even when
   a categorical grouping column is also present (e.g. "happiness by
   region over time" becomes a multi-series line, not a bar chart that
   discards the year dimension).
2. Exactly one categorical column + one numeric column -> bar.
3. Two or more numeric columns, with enough rows to be worth plotting as
   a cloud -> scatter (first two numeric columns).
4. Anything else (no clear single mapping, e.g. 3+ metrics side by side)
   -> table.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Literal

import pandas as pd

from llm.prompts import build_chart_caption_system_prompt, build_chart_caption_user_message
from llm.provider import LLMProvider, LLMProviderError
from llm.validation import validate_response

logger = logging.getLogger(__name__)

ChartType = Literal["bar", "line", "scatter", "table", "none"]

# Below this row count, a two-numeric-column result reads better as a
# table than a sparse scatter plot.
MIN_SCATTER_ROWS = 5

# A caption is one short sentence -- generous headroom, not a target.
CAPTION_MAX_TOKENS = 80
CAPTION_PREVIEW_ROWS = 8


@dataclass
class ChartSelection:
    """The auto-selected chart type plus the column roles that support it."""

    chart_type: ChartType
    x_column: str | None = None
    y_column: str | None = None
    series_column: str | None = None
    """Optional grouping column for a multi-series line (e.g. Region)."""
    reason: str = ""


def normalize_result_to_dataframe(result: Any) -> pd.DataFrame | None:
    """Coerce a sandbox result (scalar, Series, or DataFrame) into a flat DataFrame.

    Args:
        result: The value assigned to ``result`` by the generated code
            (``SandboxResult.result``).

    Returns:
        A DataFrame with a plain positional index (a *meaningful* index --
        e.g. a groupby result's named index -- is moved into a column; an
        incidental leftover index -- e.g. original row labels surviving a
        ``df[filter].sort_values(...)`` chain, common in this project's
        own few-shot examples -- is dropped instead of becoming a spurious
        numeric column that would otherwise get mistaken for the real
        metric), or ``None`` for a bare scalar (int/float/str/bool/NumPy
        scalar), since there is no chart to draw from a single number.
    """
    if isinstance(result, pd.DataFrame):
        df = result
        if isinstance(df.index, pd.MultiIndex) or df.index.name is not None:
            df = df.reset_index()
        elif not isinstance(df.index, pd.RangeIndex):
            df = df.reset_index(drop=True)
        return df
    if isinstance(result, pd.Series):
        value_name = result.name if result.name is not None else "value"
        index_name = result.index.name if result.index.name is not None else "category"
        df = result.reset_index()
        df.columns = [index_name, value_name]
        return df
    return None


def select_chart_type(df: pd.DataFrame) -> ChartSelection:
    """Pick a chart type from a result DataFrame's shape (Task C3).

    See the module docstring for the full decision order and rationale.

    Args:
        df: A normalized result DataFrame (see ``normalize_result_to_dataframe``).

    Returns:
        A ``ChartSelection`` naming the chart type and which columns fill
        which role.
    """
    if df is None or df.empty:
        return ChartSelection(chart_type="table", reason="Empty result.")

    columns = list(df.columns)
    numeric_cols = [c for c in columns if pd.api.types.is_numeric_dtype(df[c])]
    categorical_cols = [c for c in columns if c not in numeric_cols]

    year_col = next((c for c in columns if str(c).strip().lower() == "year"), None)
    if year_col and numeric_cols:
        y_col = next((c for c in numeric_cols if c != year_col), numeric_cols[0])
        series_col = next((c for c in categorical_cols if c != year_col), None)
        return ChartSelection(
            chart_type="line",
            x_column=year_col,
            y_column=y_col,
            series_column=series_col,
            reason="Year column present -- time trend.",
        )

    if len(categorical_cols) == 1 and len(numeric_cols) == 1:
        return ChartSelection(
            chart_type="bar",
            x_column=categorical_cols[0],
            y_column=numeric_cols[0],
            reason="Single categorical dimension + one metric.",
        )

    if len(numeric_cols) >= 2 and len(df) >= MIN_SCATTER_ROWS:
        return ChartSelection(
            chart_type="scatter",
            x_column=numeric_cols[0],
            y_column=numeric_cols[1],
            reason="Two numeric columns, many rows.",
        )

    return ChartSelection(chart_type="table", reason="No clear chart mapping for this result shape.")


def generate_chart_caption(
    provider: LLMProvider,
    question: str,
    selection: ChartSelection,
    df: pd.DataFrame,
) -> tuple[str | None, str | None]:
    """Ask the LLM for a one-sentence caption describing the chart (Task C3).

    Follows the same validate-don't-crash pattern as Phase 3 formatting
    and the B3 insight narratives (Task B5) -- never raises.

    Args:
        provider: A configured ``LLMProvider``.
        question: The original natural-language question.
        selection: The chart type/columns chosen by ``select_chart_type``.
        df: The (normalized) result DataFrame being charted.

    Returns:
        A tuple of (caption text or None, error message or None).
    """
    preview = df.head(CAPTION_PREVIEW_ROWS).to_string(index=False)
    system = build_chart_caption_system_prompt()
    user_message = build_chart_caption_user_message(question, selection.chart_type, preview)

    try:
        response = provider.generate(user_message, system=system, max_tokens=CAPTION_MAX_TOKENS)
    except LLMProviderError as exc:
        return None, str(exc)

    validation = validate_response(response)
    if not validation.valid:
        return None, f"LLM returned a {validation.issue} response."
    return response.text.strip().strip('"'), None
