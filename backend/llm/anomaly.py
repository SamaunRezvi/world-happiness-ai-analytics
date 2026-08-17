"""Anomaly Detection (Task D2): interactive IQR outlier scan + LLM explanations.

Reuses Task A3/B3's existing IQR machinery directly --
``data.quality.iqr_bounds`` and ``data.quality.get_outlier_rows`` -- for
the actual outlier math, rather than recomputing Tukey's-fences logic a
third time. What this module adds is the *interactive* layer Task D asks
for:

- The user picks which metric to scan from the live Advanced tab (any of
  the 7 numeric wellbeing columns), instead of the fixed
  "Happiness Score only" default `llm.insights.anomaly_outlier_report`
  uses for its static B3 report.
- Every flagged row is returned alongside the *entire* column's values so
  the frontend can render one scatter with outliers styled differently
  from normal points -- not just a table.
- The top-N most extreme flagged rows (by absolute deviation from the
  median) get a real, LLM-generated one-sentence explanation each, via
  the same ``llm.insights.generate_narrative`` helper (and therefore the
  same ``llm.provider`` abstraction and validate-don't-crash pattern) as
  every other narrative in this project -- never a hardcoded/templated
  explanation. Capped at ``MAX_EXPLAINED_ANOMALIES`` because each
  additional explained row adds real LLM latency; every flagged row is
  still shown on the chart, just not all individually explained.

A single LLM call explains all top-N rows at once (one sentence per row,
same order), rather than one call per row -- this keeps latency bounded
to one round-trip regardless of how many anomalies are flagged, which
matters on the local Ollama backend this project also targets.

Reliability note (Task B5's "don't crash" pattern, applied here too):
the local 7B model doesn't always keep each explanation aligned to its
row -- verified by repeated manual testing, it occasionally opens a
sentence with a *different* flagged row's country name (e.g. attaching
"Rwanda's high scores..." to a Singapore row) despite the prompt asking
for plain, unlabeled sentences. A wrong-country explanation is worse than
no explanation -- ``_looks_misattributed`` below discards (falls back to
``None``) any line that names a different country from the batch than
the row it would be attached to, rather than ever showing a confidently
wrong explanation.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

import duckdb
import pandas as pd

from data.loader import DEFAULT_TABLE_NAME
from data.quality import get_outlier_rows, iqr_bounds
from llm.insights import generate_narrative
from llm.provider import LLMProvider

logger = logging.getLogger(__name__)

ANOMALY_EXPLANATION_MAX_TOKENS = 512
MAX_EXPLAINED_ANOMALIES = 8

_ANOMALY_SYSTEM_PROMPT = """You are a data analyst annotating statistical \
outliers in a World Happiness Report dataset. You will be given a numbered \
list of N flagged country-year rows (an IQR outlier method already identified \
these as unusually high or low for the metric shown). For EACH row, in the \
SAME order, write exactly ONE short sentence (max ~20 words) giving a \
plausible real-world explanation for why that country-year might be an \
outlier -- e.g. conflict, a major economic/political event, a small-population \
statistical effect, a known data-collection caveat. If you don't recognize a \
specific real-world reason, give a brief plausible analytical explanation \
instead (e.g. "one of the lowest-population countries, so estimates are \
more volatile").

Output format -- follow this exactly:
- Output EXACTLY N lines, one sentence per line, in the same order as the input rows.
- Do NOT include ANY country name anywhere in any sentence -- not the row's
  own country, and not any other country. The row already identifies the
  country and year, so the sentence is just the explanation itself (e.g.
  write "Rapid economic growth and strong institutions." not
  "Singapore's rapid economic growth...").
- Do NOT number the lines, and do NOT add any heading, preamble, or blank lines."""


@dataclass
class FlaggedAnomaly:
    """One outlier row, with its LLM explanation if it was in the explained top-N."""

    country: str
    year: int
    region: str | None
    value: float
    deviation_from_median: float
    explanation: str | None = None

    def to_dict(self) -> dict:
        return {
            "country": self.country,
            "year": self.year,
            "region": self.region,
            "value": self.value,
            "deviation_from_median": self.deviation_from_median,
            "explanation": self.explanation,
        }


@dataclass
class AnomalyPoint:
    """One row's value for the full scatter (every row, flagged or not)."""

    country: str
    year: int
    region: str | None
    value: float
    is_outlier: bool

    def to_dict(self) -> dict:
        return {
            "country": self.country,
            "year": self.year,
            "region": self.region,
            "value": self.value,
            "is_outlier": self.is_outlier,
        }


@dataclass
class AnomalyResult:
    """Full result of an anomaly scan: IQR bounds, every point, and explained outliers."""

    column: str
    lower_bound: float
    upper_bound: float
    total_outliers: int
    explained_count: int
    flagged: list[FlaggedAnomaly] = field(default_factory=list)
    points: list[AnomalyPoint] = field(default_factory=list)
    explanation_error: str | None = None
    elapsed_seconds: float = 0.0

    def to_dict(self) -> dict:
        return {
            "column": self.column,
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "total_outliers": self.total_outliers,
            "explained_count": self.explained_count,
            "flagged": [f.to_dict() for f in self.flagged],
            "points": [p.to_dict() for p in self.points],
            "explanation_error": self.explanation_error,
            "elapsed_seconds": round(self.elapsed_seconds, 2),
        }


_LEADING_BULLET_RE = re.compile(r"^[-•*]\s*")
_LEADING_NUMBER_RE = re.compile(r"^\d+[\.\)]\s*")
_LEADING_LABEL_RE = re.compile(r"^[A-Za-z][\w .'-]{1,40}?(?:'s|:)\s+")


def _clean_explanation_line(line: str) -> str:
    """Strip a leading bullet/number and a leading "Country's "/"Country:" label.

    Even a *correct* country-name prefix is redundant -- the flagged
    row's country/year is already shown next to the explanation in the
    UI -- so this always strips it, not just when misattributed.
    """
    line = _LEADING_BULLET_RE.sub("", line.strip())
    line = _LEADING_NUMBER_RE.sub("", line).strip()
    line = _LEADING_LABEL_RE.sub("", line).strip()
    if line:
        line = line[0].upper() + line[1:]
    return line


def _looks_misattributed(raw_line: str, own_country: str, other_countries: set[str]) -> bool:
    """True if ``raw_line`` names a different flagged-batch country than its own row.

    See the module docstring's reliability note: the local model
    occasionally attaches one row's explanation text to a different row's
    country name. A wrong-country explanation is worse than none, so any
    line matching this is discarded rather than shown.
    """
    lower_line = raw_line.lower()
    return any(other.lower() in lower_line for other in other_countries if other != own_country)


def _sanitize_explanations(raw_lines: list[str | None], top: pd.DataFrame) -> list[str | None]:
    """Clean and validate one explanation line per row in ``top`` (see helpers above)."""
    countries_in_batch = set(top["Country"].unique())
    sanitized: list[str | None] = []
    for (_, row), raw in zip(top.iterrows(), raw_lines):
        if raw is None:
            sanitized.append(None)
            continue
        if _looks_misattributed(raw, row["Country"], countries_in_batch):
            logger.warning(
                "Discarding misattributed anomaly explanation for %s (%s): %r", row["Country"], row["Year"], raw
            )
            sanitized.append(None)
            continue
        sanitized.append(_clean_explanation_line(raw))
    return sanitized


def detect_anomalies(
    connection: duckdb.DuckDBPyConnection,
    provider: LLMProvider,
    column: str,
    table_name: str = DEFAULT_TABLE_NAME,
    max_explained: int = MAX_EXPLAINED_ANOMALIES,
) -> AnomalyResult:
    """Scan one numeric column for IQR outliers and explain the most extreme ones.

    Args:
        connection: Open DuckDB connection containing the cleaned dataset.
        provider: Configured LLM provider for the explanations.
        column: Numeric metric column to scan (e.g. "Happiness Score").
        table_name: Table to query.
        max_explained: Cap on how many of the most extreme flagged rows get
            an individual LLM explanation (every flagged row is still
            returned for charting; only the top N get ``explanation`` set).

    Returns:
        An ``AnomalyResult`` with IQR bounds, every row's value (for a
        full scatter), and the top-N flagged rows with explanations.
    """
    start = time.perf_counter()

    full_df = connection.execute(
        f'SELECT "Country", "Year", "Region", "{column}" FROM {table_name} WHERE "{column}" IS NOT NULL'
    ).df()
    _q1, _q3, _iqr, lower_bound, upper_bound = iqr_bounds(full_df[column])

    flagged_df = get_outlier_rows(connection, column, table_name=table_name)
    total_outliers = len(flagged_df)
    outlier_keys = set(zip(flagged_df["Country"], flagged_df["Year"]))

    points = [
        AnomalyPoint(
            country=row["Country"],
            year=int(row["Year"]),
            region=row["Region"] if pd.notna(row["Region"]) else None,
            value=round(float(row[column]), 4),
            is_outlier=(row["Country"], row["Year"]) in outlier_keys,
        )
        for _, row in full_df.iterrows()
    ]

    top = flagged_df.head(max_explained)
    explained_count = len(top)
    explanation_error: str | None = None
    explanations: list[str | None] = [None] * explained_count

    if explained_count > 0:
        rows_preview = "\n".join(
            f"{i + 1}. {row['Country']} ({int(row['Year'])}): {column} = {row[column]:.4f} "
            f"(deviation from median {row['deviation_from_median']:+.4f})"
            for i, (_, row) in enumerate(top.iterrows())
        )
        user_message = (
            f"Flagged {column} outliers (IQR method), most extreme first. "
            f"N = {explained_count} rows:\n\n{rows_preview}"
        )
        response_text, explanation_error = generate_narrative(
            provider, _ANOMALY_SYSTEM_PROMPT, user_message, max_tokens=ANOMALY_EXPLANATION_MAX_TOKENS
        )
        if response_text:
            raw_lines = [line.strip() for line in response_text.splitlines() if line.strip()]
            if len(raw_lines) != explained_count:
                # The model didn't return exactly one line per row -- best-effort
                # positional fill rather than dropping every explanation.
                logger.warning(
                    "Anomaly explanation line count mismatch: expected %d, got %d", explained_count, len(raw_lines)
                )
            raw_lines = (raw_lines + [None] * explained_count)[:explained_count]
            explanations = _sanitize_explanations(raw_lines, top)

    flagged = [
        FlaggedAnomaly(
            country=row["Country"],
            year=int(row["Year"]),
            region=row["Region"] if pd.notna(row["Region"]) else None,
            value=round(float(row[column]), 4),
            deviation_from_median=round(float(row["deviation_from_median"]), 4),
            explanation=explanation,
        )
        for (_, row), explanation in zip(top.iterrows(), explanations)
    ]

    return AnomalyResult(
        column=column,
        lower_bound=round(lower_bound, 4),
        upper_bound=round(upper_bound, 4),
        total_outliers=total_outliers,
        explained_count=explained_count,
        flagged=flagged,
        points=points,
        explanation_error=explanation_error,
        elapsed_seconds=time.perf_counter() - start,
    )
