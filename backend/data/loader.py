"""Data loading and schema inspection for the World Happiness dataset.

Loads the World Happiness Report (2015-2023) CSV, applies the documented
cleaning pipeline (see ``cleaning.py``), and serves the result from an
in-memory DuckDB table. Also exposes a schema inspection function that
produces structured metadata (column names, dtypes, null counts, unique
counts, sample values) suitable for injection into an LLM system prompt
(see Task B1 in CLAUDE.md).

Known data quality issues in the source CSV (documented, not silently
fixed -- see CLAUDE.md and ``cleaning.py``):
    - 28 rows have a missing ``Region`` (small territories absent from the
      region-mapping source in certain years) -- left as NULL, not imputed.
    - 1-2 rows have missing numeric values per metric column -- left as
      NULL, not imputed (see ``quality.py`` for the profiling that
      surfaces these).
    - Near-duplicate ``Region`` labels and ``Country`` name drift/footnote
      markers across source years -- normalized by ``cleaning.py``.
    - ``Life Expectancy`` mixed a raw-years and a 0-1 normalized-index
      representation across years -- rescaled by ``cleaning.py``.
    - ``Corruption Perception`` used opposite polarity in 2020/2021/2023
      versus every other year -- direction-corrected by ``cleaning.py``.
    - ``GDP per Capita`` mixed WHR's native "Logged GDP per capita"
      (2020/2021/2023) with a regression-derived "contribution to
      happiness score" on an unrelated ~0-2.2 scale (2015-2019/2022) --
      rescaled onto the log-GDP scale by ``cleaning.py``.
    - Source years used inconsistent schemas/decimal formats, normalized
      during preparation.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from data.cleaning import (
    CORRUPTION_PERCEPTION_COLUMN,
    CORRUPTION_PERCEPTION_NOTE,
    GDP_PER_CAPITA_COLUMN,
    GDP_PER_CAPITA_NOTE,
    LIFE_EXPECTANCY_COLUMN,
    LIFE_EXPECTANCY_NOTE,
    CleaningReport,
    clean_dataset,
)
from data.schema import ColumnProfile, DatasetSchema

DEFAULT_TABLE_NAME = "happiness"
DEFAULT_CSV_PATH = Path(__file__).resolve().parents[2] / "data" / "world_happiness_2015_2023.csv"

# Number of representative sample (non-null) values to capture per column
# for LLM prompt context.
SAMPLE_VALUES_PER_COLUMN = 5

# Column-level clarifications injected into the schema so downstream
# consumers (LLM prompt context, UI) don't misread a cleaned column's
# units/direction -- see cleaning.py for the underlying fixes.
COLUMN_NOTES: dict[str, str] = {
    LIFE_EXPECTANCY_COLUMN: LIFE_EXPECTANCY_NOTE,
    CORRUPTION_PERCEPTION_COLUMN: CORRUPTION_PERCEPTION_NOTE,
    GDP_PER_CAPITA_COLUMN: GDP_PER_CAPITA_NOTE,
}


def load_raw_dataframe(csv_path: Path | str = DEFAULT_CSV_PATH) -> pd.DataFrame:
    """Read the source CSV into a DataFrame with no cleaning applied.

    Exposed separately so callers (e.g. the quality profiler, verification
    scripts) can compare pre- and post-cleaning state side by side.

    Args:
        csv_path: Path to the source CSV file.

    Returns:
        The raw DataFrame, exactly as read from disk.

    Raises:
        FileNotFoundError: If ``csv_path`` does not exist.
    """
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset CSV not found at: {csv_path}")
    return pd.read_csv(csv_path)


def load_dataset(
    csv_path: Path | str = DEFAULT_CSV_PATH,
    table_name: str = DEFAULT_TABLE_NAME,
    apply_cleaning: bool = True,
) -> tuple[duckdb.DuckDBPyConnection, CleaningReport | None]:
    """Load the World Happiness CSV into a fresh in-memory DuckDB connection.

    Args:
        csv_path: Path to the source CSV file.
        table_name: Name to give the resulting DuckDB table.
        apply_cleaning: If True (default), runs the documented cleaning
            pipeline (region/country normalization) before loading into
            DuckDB. If False, loads the raw, unmodified CSV -- useful for
            before/after comparisons.

    Returns:
        A tuple of (DuckDB connection with ``table_name`` populated,
        ``CleaningReport`` describing what was changed -- or ``None`` if
        ``apply_cleaning`` is False).

    Raises:
        FileNotFoundError: If ``csv_path`` does not exist.
    """
    raw_df = load_raw_dataframe(csv_path)

    if apply_cleaning:
        dataframe, report = clean_dataset(raw_df)
    else:
        dataframe, report = raw_df, None

    connection = duckdb.connect(database=":memory:")
    connection.register("_load_source", dataframe)
    connection.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM _load_source")
    connection.unregister("_load_source")

    return connection, report


def inspect_schema(
    connection: duckdb.DuckDBPyConnection,
    table_name: str = DEFAULT_TABLE_NAME,
) -> DatasetSchema:
    """Profile a DuckDB table and return a structured schema description.

    For each column this computes the DuckDB dtype, null count/percentage,
    distinct value count, and up to ``SAMPLE_VALUES_PER_COLUMN`` sample
    non-null values. Numeric columns additionally get min/max bounds.

    Args:
        connection: An open DuckDB connection containing ``table_name``.
        table_name: Name of the table to profile.

    Returns:
        A ``DatasetSchema`` instance describing the table.
    """
    row_count = connection.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]

    describe_rows = connection.execute(f"DESCRIBE {table_name}").fetchall()
    column_names = [row[0] for row in describe_rows]
    column_dtypes = {row[0]: row[1] for row in describe_rows}

    numeric_dtype_prefixes = ("BIGINT", "INTEGER", "DOUBLE", "FLOAT", "DECIMAL", "HUGEINT", "SMALLINT")

    columns: list[ColumnProfile] = []
    for name in column_names:
        dtype = column_dtypes[name]
        quoted = f'"{name}"'

        null_count = connection.execute(
            f"SELECT COUNT(*) FROM {table_name} WHERE {quoted} IS NULL"
        ).fetchone()[0]
        null_percentage = round((null_count / row_count) * 100, 2) if row_count else 0.0

        unique_count = connection.execute(
            f"SELECT COUNT(DISTINCT {quoted}) FROM {table_name}"
        ).fetchone()[0]

        sample_rows = connection.execute(
            f"""
            SELECT DISTINCT {quoted} FROM {table_name}
            WHERE {quoted} IS NOT NULL
            LIMIT {SAMPLE_VALUES_PER_COLUMN}
            """
        ).fetchall()
        sample_values = [row[0] for row in sample_rows]

        min_value = None
        max_value = None
        if dtype.upper().startswith(numeric_dtype_prefixes):
            bounds = connection.execute(
                f"SELECT MIN({quoted}), MAX({quoted}) FROM {table_name}"
            ).fetchone()
            min_value, max_value = bounds[0], bounds[1]

        columns.append(
            ColumnProfile(
                name=name,
                dtype=dtype,
                null_count=null_count,
                null_percentage=null_percentage,
                unique_count=unique_count,
                sample_values=sample_values,
                min_value=min_value,
                max_value=max_value,
                note=COLUMN_NOTES.get(name),
            )
        )

    return DatasetSchema(
        table_name=table_name,
        row_count=row_count,
        column_count=len(columns),
        columns=columns,
    )


if __name__ == "__main__":
    import json

    conn, cleaning_report = load_dataset()
    schema = inspect_schema(conn)
    print(json.dumps(schema.to_dict(), indent=2, default=str))
    if cleaning_report:
        print(json.dumps(cleaning_report.to_dict(), indent=2, default=str))
