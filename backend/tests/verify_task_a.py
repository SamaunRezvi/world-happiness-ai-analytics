"""Manual verification script for Task A (data layer).

Runs schema inspection, a direct aggregation query, and a filtered
aggregation query against the real dataset, printing results and timing
so Task A1/A2/A4 can be checked by hand before moving on to Task B.

Usage (from backend/):
    python -m tests.verify_task_a
"""

from __future__ import annotations

import json
import logging

from data.loader import inspect_schema, load_dataset
from data.query_engine import RangeFilter, run_aggregation, run_filtered_query

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def main() -> None:
    """Run schema inspection plus both query engine modes and print results."""
    connection = load_dataset()

    print("=" * 80)
    print("A1: SCHEMA INSPECTION")
    print("=" * 80)
    schema = inspect_schema(connection)
    print(json.dumps(schema.to_dict(), indent=2, default=str))

    print("\n" + "=" * 80)
    print("A2: DIRECT AGGREGATION - mean Happiness Score by Region")
    print("=" * 80)
    agg_result = run_aggregation(
        connection,
        group_by=["Region"],
        metrics={"Happiness Score": "mean", "Country": "count"},
    )
    print(agg_result.dataframe.to_string(index=False))
    print(f"\nExecution time: {agg_result.execution_time_ms:.2f}ms")
    print(f"SQL: {agg_result.sql}")

    print("\n" + "=" * 80)
    print("A2: FILTERED QUERY - avg Happiness Score by Region, Year >= 2020, Region in (Western Europe, North America)")
    print("=" * 80)
    filtered_result = run_filtered_query(
        connection,
        metrics={"Happiness Score": "mean"},
        group_by=["Region", "Year"],
        categorical_filters={"Region": ["Western Europe", "North America"]},
        range_filters=[RangeFilter(column="Year", operator="gte", value=2020)],
        order_by="Region",
        descending=False,
    )
    print(filtered_result.dataframe.to_string(index=False))
    print(f"\nExecution time: {filtered_result.execution_time_ms:.2f}ms")
    print(f"SQL: {filtered_result.sql}")

    print("\n" + "=" * 80)
    print("A4: PERFORMANCE CHECK")
    print("=" * 80)
    threshold_ms = 500
    status = "PASS" if filtered_result.execution_time_ms < threshold_ms else "FAIL"
    print(f"Filtered aggregation took {filtered_result.execution_time_ms:.2f}ms (threshold {threshold_ms}ms): {status}")


if __name__ == "__main__":
    main()
