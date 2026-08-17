"""Data quality profiling for the World Happiness dataset (Task A3).

Reports, per column: missing-value percentage, and (for numeric columns)
mean/median/std/min/max plus IQR-based outlier counts. Also reports the
exact-duplicate row count for the whole table.

Design note on missing values: CLAUDE.md documents that 1-2 rows per
numeric column and 28 rows in ``Region`` are missing in the source data,
and explicitly says to document rather than silently fix this. In line
with standing rule 2 ("no hardcoded data or fake results"), this module
does **not** impute missing values -- fabricating a plausible-looking
number for a missing Happiness Score or Region would misrepresent the
real dataset. Missing values are reported here so the UI/report can be
transparent about them instead.

Outlier detection uses the standard IQR method (Tukey's fences):
a value is flagged if it falls outside [Q1 - 1.5*IQR, Q3 + 1.5*IQR].
Outliers are reported as counts, not removed -- for this dataset (a
happiness index with real skewed regional distributions, e.g.
Sub-Saharan Africa scores), IQR outliers are often genuine extreme
values worth surfacing in an Anomaly/Outlier Report (Task B3), not
data-entry errors to be dropped.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import duckdb
import pandas as pd

from data.cleaning import CleaningReport
from data.loader import DEFAULT_TABLE_NAME

# Columns treated as numeric metrics for statistics/outlier detection.
# "Year" is numeric but a calendar identifier, not a metric distribution,
# so it is excluded from mean/std/outlier reporting.
NUMERIC_METRIC_COLUMNS = (
    "Happiness Score",
    "GDP per Capita",
    "Social Support",
    "Life Expectancy",
    "Freedom",
    "Generosity",
    "Corruption Perception",
)


@dataclass
class ColumnQualityStats:
    """Missing-value and (for numeric columns) descriptive statistics."""

    name: str
    missing_count: int
    missing_percentage: float
    mean: float | None = None
    median: float | None = None
    std: float | None = None
    min_value: float | None = None
    max_value: float | None = None

    def to_dict(self) -> dict:
        """Return a JSON-serializable dict representation."""
        return {
            "name": self.name,
            "missing_count": self.missing_count,
            "missing_percentage": self.missing_percentage,
            "mean": self.mean,
            "median": self.median,
            "std": self.std,
            "min": self.min_value,
            "max": self.max_value,
        }


@dataclass
class OutlierReport:
    """IQR-based outlier summary for one numeric column."""

    column: str
    q1: float
    q3: float
    iqr: float
    lower_bound: float
    upper_bound: float
    outlier_count: int
    outlier_percentage: float

    def to_dict(self) -> dict:
        """Return a JSON-serializable dict representation."""
        return {
            "column": self.column,
            "q1": self.q1,
            "q3": self.q3,
            "iqr": self.iqr,
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "outlier_count": self.outlier_count,
            "outlier_percentage": self.outlier_percentage,
        }


@dataclass
class DataQualityReport:
    """Full data quality profile of the dataset."""

    row_count: int
    duplicate_row_count: int
    duplicate_percentage: float
    columns: list[ColumnQualityStats] = field(default_factory=list)
    outliers: list[OutlierReport] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Return a JSON-serializable dict representation."""
        return {
            "row_count": self.row_count,
            "duplicate_row_count": self.duplicate_row_count,
            "duplicate_percentage": self.duplicate_percentage,
            "columns": [col.to_dict() for col in self.columns],
            "outliers": [outlier.to_dict() for outlier in self.outliers],
        }


def iqr_bounds(series: pd.Series) -> tuple[float, float, float, float, float]:
    """Compute Tukey's-fences IQR bounds for a (already NaN-dropped) series.

    Shared by ``profile_dataset`` (outlier counts), ``get_outlier_rows``
    (actual flagged rows, for Task B3's Anomaly/Outlier Report), and
    ``llm.anomaly`` (Task D2's interactive anomaly scan) so the bound
    calculation is defined exactly once.

    Returns:
        A tuple of (q1, q3, iqr, lower_bound, upper_bound).
    """
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, iqr, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def profile_dataset(
    connection: duckdb.DuckDBPyConnection,
    table_name: str = DEFAULT_TABLE_NAME,
) -> DataQualityReport:
    """Profile a DuckDB table for missing values, duplicates, and outliers.

    Fetches the table into a DataFrame (the dataset is small -- ~1,400
    rows -- so this is simpler and clearer than equivalent SQL window
    functions) and computes statistics with pandas.

    Args:
        connection: Open DuckDB connection containing ``table_name``.
        table_name: Name of the table to profile.

    Returns:
        A ``DataQualityReport`` with per-column stats and IQR outliers.
    """
    df = connection.execute(f"SELECT * FROM {table_name}").df()
    row_count = len(df)

    duplicate_count = int(df.duplicated(keep="first").sum())
    duplicate_percentage = round((duplicate_count / row_count) * 100, 2) if row_count else 0.0

    columns: list[ColumnQualityStats] = []
    for column in df.columns:
        missing_count = int(df[column].isna().sum())
        missing_percentage = round((missing_count / row_count) * 100, 2) if row_count else 0.0

        if column in NUMERIC_METRIC_COLUMNS:
            series = df[column].dropna()
            columns.append(
                ColumnQualityStats(
                    name=column,
                    missing_count=missing_count,
                    missing_percentage=missing_percentage,
                    mean=round(float(series.mean()), 4) if not series.empty else None,
                    median=round(float(series.median()), 4) if not series.empty else None,
                    std=round(float(series.std()), 4) if not series.empty else None,
                    min_value=round(float(series.min()), 4) if not series.empty else None,
                    max_value=round(float(series.max()), 4) if not series.empty else None,
                )
            )
        else:
            columns.append(
                ColumnQualityStats(
                    name=column,
                    missing_count=missing_count,
                    missing_percentage=missing_percentage,
                )
            )

    outliers: list[OutlierReport] = []
    for column in NUMERIC_METRIC_COLUMNS:
        series = df[column].dropna()
        if series.empty:
            continue

        q1, q3, iqr, lower_bound, upper_bound = iqr_bounds(series)
        outlier_mask = (series < lower_bound) | (series > upper_bound)
        outlier_count = int(outlier_mask.sum())
        outlier_percentage = round((outlier_count / row_count) * 100, 2) if row_count else 0.0

        outliers.append(
            OutlierReport(
                column=column,
                q1=round(q1, 4),
                q3=round(q3, 4),
                iqr=round(iqr, 4),
                lower_bound=round(lower_bound, 4),
                upper_bound=round(upper_bound, 4),
                outlier_count=outlier_count,
                outlier_percentage=outlier_percentage,
            )
        )

    return DataQualityReport(
        row_count=row_count,
        duplicate_row_count=duplicate_count,
        duplicate_percentage=duplicate_percentage,
        columns=columns,
        outliers=outliers,
    )


def get_outlier_rows(
    connection: duckdb.DuckDBPyConnection,
    column: str,
    table_name: str = DEFAULT_TABLE_NAME,
    id_columns: tuple[str, ...] = ("Country", "Year", "Region"),
) -> pd.DataFrame:
    """Return the actual rows flagged as IQR outliers for one numeric column.

    Reuses the same ``iqr_bounds`` calculation as ``profile_dataset`` --
    Task B3's Anomaly/Outlier Report needs the specific flagged
    country-year rows (not just a count) to hand to the LLM for narrative
    explanation.

    Args:
        connection: Open DuckDB connection containing ``table_name``.
        column: Numeric column to check for outliers.
        table_name: Name of the table to query.
        id_columns: Identifying columns to include alongside the value.

    Returns:
        A DataFrame of ``id_columns + [column, "deviation_from_median"]``
        for every flagged row, sorted by absolute deviation (largest
        first). Empty if the column has no non-null values.
    """
    df = connection.execute(f"SELECT * FROM {table_name}").df()
    series = df[column].dropna()
    if series.empty:
        return pd.DataFrame(columns=[*id_columns, column, "deviation_from_median"])

    _q1, _q3, _iqr, lower_bound, upper_bound = iqr_bounds(series)
    median = float(series.median())

    outlier_mask = (df[column] < lower_bound) | (df[column] > upper_bound)
    flagged = df.loc[outlier_mask, [*id_columns, column]].copy()
    flagged["deviation_from_median"] = (flagged[column] - median).round(4)

    return flagged.reindex(flagged["deviation_from_median"].abs().sort_values(ascending=False).index).reset_index(
        drop=True
    )


def get_quality_summary(
    connection: duckdb.DuckDBPyConnection,
    table_name: str = DEFAULT_TABLE_NAME,
    cleaning_report: CleaningReport | None = None,
) -> dict:
    """Build the combined data-quality summary shape for the UI summary card.

    Combines the profiling report (missing values, duplicates, outliers)
    with the cleaning report (what was normalized on load) into a single
    JSON-serializable dict. This is the backend data shape for Task A3's
    "data quality summary card" -- no UI/endpoint wiring yet.

    Args:
        connection: Open DuckDB connection containing ``table_name``.
        table_name: Name of the table to profile.
        cleaning_report: Optional ``CleaningReport`` from ``load_dataset``,
            included in the summary if provided.

    Returns:
        A dict combining profiling and cleaning results.
    """
    quality_report = profile_dataset(connection, table_name)
    return {
        "quality": quality_report.to_dict(),
        "cleaning": cleaning_report.to_dict() if cleaning_report else None,
    }
