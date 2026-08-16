"""Data loading and schema inspection for the World Happiness dataset.

Loads the World Happiness Report (2015-2023) CSV into an in-memory DuckDB
table and exposes a schema inspection function that produces structured
metadata (column names, dtypes, null counts, unique counts, sample values)
suitable for injection into an LLM system prompt (see Task B1 in CLAUDE.md).

Known data quality issues in the source CSV (documented, not silently
fixed -- see CLAUDE.md):
    - 28 rows have a missing ``Region`` (small territories absent from the
      region-mapping source in certain years).
    - 1-2 rows have missing numeric values.
    - Source years used inconsistent schemas/decimal formats, normalized
      during preparation.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from data.schema import ColumnProfile, DatasetSchema

DEFAULT_TABLE_NAME = "happiness"
DEFAULT_CSV_PATH = Path(__file__).resolve().parents[2] / "data" / "world_happiness_2015_2023.csv"

# Number of representative sample (non-null) values to capture per column
# for LLM prompt context.
SAMPLE_VALUES_PER_COLUMN = 5


def load_dataset(
    csv_path: Path | str = DEFAULT_CSV_PATH,
    table_name: str = DEFAULT_TABLE_NAME,
) -> duckdb.DuckDBPyConnection:
    """Load the World Happiness CSV into a fresh in-memory DuckDB connection.

    Args:
        csv_path: Path to the source CSV file.
        table_name: Name to give the resulting DuckDB table.

    Returns:
        An open DuckDB connection with ``table_name`` populated from the CSV.

    Raises:
        FileNotFoundError: If ``csv_path`` does not exist.
    """
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset CSV not found at: {csv_path}")

    connection = duckdb.connect(database=":memory:")
    connection.execute(
        f"""
        CREATE OR REPLACE TABLE {table_name} AS
        SELECT * FROM read_csv_auto(?, header=True)
        """,
        [str(csv_path)],
    )
    return connection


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

    conn = load_dataset()
    schema = inspect_schema(conn)
    print(json.dumps(schema.to_dict(), indent=2, default=str))
