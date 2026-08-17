"""Preset analytical insight generators (Task B3).

Three presets, each following the same pattern: run a real, curated
aggregation against the cleaned dataset (CLAUDE.md standing rule 2 -- no
fabricated numbers), render those results as a deterministic Markdown
table built directly from the pandas output, then ask the configured LLM
provider for a short narrative to append after the table.

Building the numeric table ourselves rather than asking the LLM to
transcribe the numbers is a deliberate reliability choice (ties into Task
B5): it removes an entire class of possible LLM error (mis-stating a
number) from the parts of the output that must be exactly correct, and
leaves the LLM's job to what it's actually good at -- explaining what the
real numbers mean.

1. ``dataset_overview`` -- summary statistics, region breakdown, top/bottom
   countries by Happiness Score.
2. ``trend_comparison_analysis`` -- Nordic countries vs. South Asia region,
   both as a multi-year trend and a 2015-vs-2023 change comparison.
3. ``anomaly_outlier_report`` -- reuses the IQR outlier logic from
   ``data.quality`` (``get_outlier_rows``) to flag specific country-year
   anomalies in Happiness Score, plus a quick outlier-rate summary across
   every numeric metric.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import duckdb
import pandas as pd

from data.loader import DEFAULT_TABLE_NAME
from data.quality import NUMERIC_METRIC_COLUMNS, get_outlier_rows, profile_dataset
from data.query_engine import run_aggregation
from llm.provider import LLMProvider, LLMProviderError
from llm.validation import validate_response

logger = logging.getLogger(__name__)

INSIGHT_MAX_TOKENS = 1024

# Nordic countries as commonly grouped in happiness/wellbeing research --
# not a Region in this dataset's taxonomy (they sit inside "Western
# Europe"), so pulled by an explicit Country list for the comparison.
NORDIC_COUNTRIES = ["Denmark", "Finland", "Iceland", "Norway", "Sweden"]

_INSIGHT_SYSTEM_PROMPT = """You are a data analyst writing the commentary section \
of an automated report. You will be given a Markdown table of real, already-computed \
results. Write 2-4 sentences of Markdown narrative that:

- Highlights the most notable pattern(s) in the table -- don't just restate every row.
- Adds brief, relevant context where genuinely useful.
- Does NOT repeat the table or invent numbers not present in it.
- Does NOT mention "the table", "the data provided", or similar meta-references \
-- write as if presenting findings directly.
"""


@dataclass
class InsightResult:
    """One preset insight's output: a deterministic table plus LLM narrative."""

    title: str
    table_markdown: str
    """The deterministic Markdown table, built directly from real query results."""
    narrative: str | None
    """The LLM's commentary, or None if generation failed (see ``error``)."""
    elapsed_seconds: float
    error: str | None = None

    @property
    def markdown(self) -> str:
        """Full report section: heading, table, then narrative (if any)."""
        parts = [f"## {self.title}", "", self.table_markdown]
        if self.narrative:
            parts += ["", self.narrative]
        elif self.error:
            parts += ["", f"*Narrative unavailable: {self.error}*"]
        return "\n".join(parts)


def generate_narrative(
    provider: LLMProvider,
    system: str,
    user_message: str,
    max_tokens: int = INSIGHT_MAX_TOKENS,
) -> tuple[str | None, str | None]:
    """Call the provider for narrative commentary, handling failures gracefully.

    Shared by every "curated real data -> LLM narrative" call in this
    project -- Task B3's three presets below, and Task D's Comparative
    Analysis (``llm.comparative``) and Anomaly Detection
    (``llm.anomaly``) explanations -- so the validate-don't-crash pattern
    (Task B5) and the provider-call plumbing live in exactly one place
    instead of being re-implemented per feature.

    Args:
        provider: A configured ``LLMProvider``.
        system: The system prompt for this narrative call (each caller
            supplies its own -- e.g. ``_INSIGHT_SYSTEM_PROMPT`` below).
        user_message: The user-turn content (typically a Markdown table
            of real, already-computed results).
        max_tokens: Upper bound on generated tokens.

    Returns:
        A tuple of (narrative text or None, error message or None) -- never
        raises, per Task B5's "don't crash" requirement.
    """
    try:
        response = provider.generate(user_message, system=system, max_tokens=max_tokens)
    except LLMProviderError as exc:
        return None, str(exc)

    validation = validate_response(response)
    if not validation.valid:
        return None, f"LLM returned a {validation.issue} response."
    return response.text.strip(), None


def dataset_overview(
    connection: duckdb.DuckDBPyConnection,
    provider: LLMProvider,
    table_name: str = DEFAULT_TABLE_NAME,
) -> InsightResult:
    """Preset 1: summary statistics, region breakdown, and top/bottom-N countries.

    Args:
        connection: Open DuckDB connection containing the cleaned dataset.
        provider: Configured LLM provider for the narrative.
        table_name: Table to query.

    Returns:
        An ``InsightResult`` with the overview table and narrative.
    """
    start = time.perf_counter()
    df = connection.execute(f"SELECT * FROM {table_name}").df()

    row_count = len(df)
    country_count = df["Country"].nunique()
    region_count = df["Region"].nunique(dropna=True)
    year_min, year_max = int(df["Year"].min()), int(df["Year"].max())

    happiness = df["Happiness Score"].dropna()
    stats_line = (
        f"| Rows | Countries | Regions | Years | Mean Happiness | Median | Std Dev | Min | Max |\n"
        f"|---|---|---|---|---|---|---|---|---|\n"
        f"| {row_count} | {country_count} | {region_count} | {year_min}-{year_max} "
        f"| {happiness.mean():.3f} | {happiness.median():.3f} | {happiness.std():.3f} "
        f"| {happiness.min():.3f} | {happiness.max():.3f} |"
    )

    latest = df[df["Year"] == year_max]
    top5 = latest.nlargest(5, "Happiness Score")[["Country", "Happiness Score"]]
    bottom5 = latest.nsmallest(5, "Happiness Score")[["Country", "Happiness Score"]]

    def _rank_table(rows: pd.DataFrame) -> str:
        lines = ["| Country | Happiness Score |", "|---|---|"]
        lines += [f"| {r.Country} | {r._2:.3f} |" for r in rows.itertuples()]
        return "\n".join(lines)

    region_agg = run_aggregation(
        connection, group_by=["Region"], metrics={"Happiness Score": "mean"}, table_name=table_name, descending=True
    ).dataframe
    region_lines = ["| Region | Mean Happiness Score |", "|---|---|"]
    region_lines += [f"| {r.Region} | {r.happiness_score_mean:.3f} |" for r in region_agg.itertuples() if pd.notna(r.Region)]

    table_markdown = (
        f"**Overall summary ({year_min}-{year_max}):**\n\n{stats_line}\n\n"
        f"**Top 5 happiest countries ({year_max}):**\n\n{_rank_table(top5)}\n\n"
        f"**Bottom 5 least happy countries ({year_max}):**\n\n{_rank_table(bottom5)}\n\n"
        f"**Mean Happiness Score by region (all years):**\n\n" + "\n".join(region_lines)
    )

    user_message = f"Dataset overview results:\n\n{table_markdown}"
    narrative, error = generate_narrative(provider, _INSIGHT_SYSTEM_PROMPT, user_message)

    return InsightResult(
        title="Dataset Overview",
        table_markdown=table_markdown,
        narrative=narrative,
        elapsed_seconds=time.perf_counter() - start,
        error=error,
    )


def trend_comparison_analysis(
    connection: duckdb.DuckDBPyConnection,
    provider: LLMProvider,
    table_name: str = DEFAULT_TABLE_NAME,
) -> InsightResult:
    """Preset 2: Nordic countries vs. South Asia -- trend and comparison.

    Covers both angles CLAUDE.md suggests for this dataset in one preset:
    a multi-year trend per group, and an explicit 2015-vs-latest-year
    change comparison between the two groups.

    Args:
        connection: Open DuckDB connection containing the cleaned dataset.
        provider: Configured LLM provider for the narrative.
        table_name: Table to query.

    Returns:
        An ``InsightResult`` with the comparison table and narrative.
    """
    start = time.perf_counter()
    df = connection.execute(f"SELECT * FROM {table_name}").df()

    nordic = df[df["Country"].isin(NORDIC_COUNTRIES)]
    south_asia = df[df["Region"] == "South Asia"]

    nordic_by_year = nordic.groupby("Year")["Happiness Score"].mean()
    south_asia_by_year = south_asia.groupby("Year")["Happiness Score"].mean()
    years = sorted(set(nordic_by_year.index) | set(south_asia_by_year.index))

    trend_lines = ["| Year | Nordic (mean) | South Asia (mean) |", "|---|---|---|"]
    for year in years:
        n_val = f"{nordic_by_year.get(year, float('nan')):.3f}" if year in nordic_by_year.index else "-"
        s_val = f"{south_asia_by_year.get(year, float('nan')):.3f}" if year in south_asia_by_year.index else "-"
        trend_lines.append(f"| {year} | {n_val} | {s_val} |")

    year_first, year_last = years[0], years[-1]

    def _change_row(label: str, series: pd.Series) -> str:
        first, last = series.loc[year_first], series.loc[year_last]
        pct = (last - first) / first * 100 if first else float("nan")
        return f"| {label} | {first:.3f} | {last:.3f} | {pct:+.1f}% |"

    change_lines = [
        f"| Group | {year_first} | {year_last} | Change |",
        "|---|---|---|---|",
        _change_row("Nordic", nordic_by_year),
        _change_row("South Asia", south_asia_by_year),
    ]

    table_markdown = (
        f"**Mean Happiness Score by year -- Nordic ({', '.join(NORDIC_COUNTRIES)}) vs. South Asia region:**\n\n"
        + "\n".join(trend_lines)
        + f"\n\n**Change from {year_first} to {year_last}:**\n\n"
        + "\n".join(change_lines)
    )

    user_message = f"Trend and comparison results:\n\n{table_markdown}"
    narrative, error = generate_narrative(provider, _INSIGHT_SYSTEM_PROMPT, user_message)

    return InsightResult(
        title="Trend & Comparison Analysis: Nordic Countries vs. South Asia",
        table_markdown=table_markdown,
        narrative=narrative,
        elapsed_seconds=time.perf_counter() - start,
        error=error,
    )


def anomaly_outlier_report(
    connection: duckdb.DuckDBPyConnection,
    provider: LLMProvider,
    table_name: str = DEFAULT_TABLE_NAME,
    focus_column: str = "Happiness Score",
    max_flagged_rows: int = 10,
) -> InsightResult:
    """Preset 3: IQR-based anomaly/outlier report with LLM explanation.

    Reuses ``data.quality.get_outlier_rows`` (same IQR-bounds calculation
    as Task A3's profiling) rather than recomputing outlier logic here.

    Args:
        connection: Open DuckDB connection containing the cleaned dataset.
        provider: Configured LLM provider for the narrative.
        table_name: Table to query.
        focus_column: Numeric column to deep-dive into flagged rows for.
        max_flagged_rows: Cap on flagged rows shown (largest deviation first).

    Returns:
        An ``InsightResult`` with the outlier table and narrative.
    """
    start = time.perf_counter()

    quality_report = profile_dataset(connection, table_name)
    summary_lines = ["| Column | Outliers | % of rows | IQR bounds |", "|---|---|---|---|"]
    for outlier in quality_report.outliers:
        summary_lines.append(
            f"| {outlier.column} | {outlier.outlier_count} | {outlier.outlier_percentage}% "
            f"| [{outlier.lower_bound}, {outlier.upper_bound}] |"
        )

    flagged = get_outlier_rows(connection, focus_column, table_name=table_name)
    if flagged.empty:
        flagged_markdown = f"*No IQR outliers found for {focus_column}.*"
    else:
        shown = flagged.head(max_flagged_rows)
        flagged_lines = [f"| Country | Year | Region | {focus_column} | Deviation from median |", "|---|---|---|---|---|"]
        # iterrows(), not itertuples(): focus_column names (e.g. "Happiness
        # Score") contain spaces, which itertuples() silently renames to
        # positional fields like "_4" -- iterrows() keeps exact-name access.
        for _, row in shown.iterrows():
            region = row["Region"] if pd.notna(row["Region"]) else "-"
            flagged_lines.append(
                f"| {row['Country']} | {row['Year']} | {region} "
                f"| {row[focus_column]:.4f} | {row['deviation_from_median']:+.4f} |"
            )
        flagged_markdown = "\n".join(flagged_lines)
        if len(flagged) > max_flagged_rows:
            flagged_markdown += f"\n\n*({len(flagged) - max_flagged_rows} more not shown)*"

    table_markdown = (
        f"**Outlier rate across all numeric metrics (IQR method, Tukey's fences):**\n\n"
        + "\n".join(summary_lines)
        + f"\n\n**Flagged {focus_column} outliers (specific country-year rows):**\n\n"
        + flagged_markdown
    )

    user_message = (
        f"Anomaly/outlier detection results (IQR method: values outside "
        f"[Q1 - 1.5*IQR, Q3 + 1.5*IQR] are flagged):\n\n{table_markdown}\n\n"
        f"Explain what stands out about the flagged {focus_column} outliers -- "
        f"if you recognize any of the flagged country/year combinations as tied to "
        f"a known real-world event, briefly note it; otherwise describe the pattern."
    )
    narrative, error = generate_narrative(provider, _INSIGHT_SYSTEM_PROMPT, user_message)

    return InsightResult(
        title="Anomaly & Outlier Report",
        table_markdown=table_markdown,
        narrative=narrative,
        elapsed_seconds=time.perf_counter() - start,
        error=error,
    )
