"""Manual verification script for Task A (data layer).

Runs schema inspection, cleaning (with before/after comparison), data
quality profiling, and both query engine modes against the real dataset,
printing results and timing so Task A1/A2/A3/A4 can be checked by hand
before moving on to Task B.

Usage (from backend/):
    python -m tests.verify_task_a
"""

from __future__ import annotations

import json
import logging

from data.loader import inspect_schema, load_dataset, load_raw_dataframe
from data.query_engine import RangeFilter, run_aggregation, run_filtered_query
from data.quality import get_quality_summary

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def main() -> None:
    """Run schema inspection, cleaning, quality profiling, and both query modes."""
    print("=" * 80)
    print("A3: CLEANING — BEFORE STATE (raw CSV, no cleaning)")
    print("=" * 80)
    raw_df = load_raw_dataframe()
    print(f"Rows: {len(raw_df)}")
    print(f"Distinct Region labels: {raw_df['Region'].nunique(dropna=True)} -> {sorted(raw_df['Region'].dropna().unique().tolist())}")
    print(f"Distinct Country labels: {raw_df['Country'].nunique(dropna=True)}")
    print("\nLife Expectancy min/max by Year (raw — shows the two-scale mismatch):")
    print(raw_df.groupby("Year")["Life Expectancy"].agg(["min", "max", "mean"]).to_string())
    print("\nCorruption Perception mean by Year, for known-stable countries (raw — shows the direction flip):")
    anchor_countries = ["Denmark", "Finland", "Venezuela", "Afghanistan"]
    print(
        raw_df[raw_df["Country"].isin(anchor_countries)]
        .pivot_table(index="Country", columns="Year", values="Corruption Perception")
        .round(3)
        .to_string()
    )
    print("\nGDP per Capita min/max by Year (raw — shows the two-scale mismatch):")
    print(raw_df.groupby("Year")["GDP per Capita"].agg(["min", "max", "mean"]).to_string())
    print("\nGDP per Capita by Year, for reference countries with known real-world GDP (raw — shows the scale gap):")
    gdp_reference_countries = ["Luxembourg", "Norway", "Denmark", "United States", "Burundi", "Niger", "Sierra Leone"]
    print(
        raw_df[raw_df["Country"].isin(gdp_reference_countries)]
        .pivot_table(index="Country", columns="Year", values="GDP per Capita")
        .round(3)
        .to_string()
    )

    print("\n" + "=" * 80)
    print("A3: CLEANING — APPLYING PIPELINE (region + country + Life Expectancy scale + Corruption Perception direction + GDP per Capita scale)")
    print("=" * 80)
    connection, cleaning_report = load_dataset()
    print(json.dumps(cleaning_report.to_dict(), indent=2, default=str))

    print("\n" + "=" * 80)
    print("A3: CLEANING — AFTER STATE (cleaned table)")
    print("=" * 80)
    cleaned_df = connection.execute("SELECT * FROM happiness").df()
    print(f"Rows: {len(cleaned_df)}")
    print(f"Distinct Region labels: {cleaned_df['Region'].nunique(dropna=True)} -> {sorted(cleaned_df['Region'].dropna().unique().tolist())}")
    print(f"Distinct Country labels: {cleaned_df['Country'].nunique(dropna=True)}")
    print("\nLife Expectancy min/max by Year (after rescaling — should now all be ~0-1):")
    print(cleaned_df.groupby("Year")["Life Expectancy"].agg(["min", "max", "mean"]).to_string())
    print("\nCorruption Perception mean by Year, for known-stable countries (after fix — Denmark/Finland should stay high, Venezuela/Afghanistan low, in every year):")
    print(
        cleaned_df[cleaned_df["Country"].isin(anchor_countries)]
        .pivot_table(index="Country", columns="Year", values="Corruption Perception")
        .round(3)
        .to_string()
    )
    print("\nGDP per Capita min/max by Year (after rescaling — should now be one consistent log-GDP scale across all 9 years):")
    print(cleaned_df.groupby("Year")["GDP per Capita"].agg(["min", "max", "mean"]).to_string())
    print("\nGDP per Capita by Year, for reference countries (after fix — should now be continuous across years, not a jump at 2020/2021/2023):")
    print(
        cleaned_df[cleaned_df["Country"].isin(gdp_reference_countries)]
        .pivot_table(index="Country", columns="Year", values="GDP per Capita")
        .round(3)
        .to_string()
    )

    print("\n" + "=" * 80)
    print("A1: SCHEMA INSPECTION (post-cleaning)")
    print("=" * 80)
    schema = inspect_schema(connection)
    print(json.dumps(schema.to_dict(), indent=2, default=str))

    print("\n" + "=" * 80)
    print("A3: DATA QUALITY SUMMARY (missing %, duplicates, IQR outliers, column stats)")
    print("=" * 80)
    quality_summary = get_quality_summary(connection, cleaning_report=cleaning_report)
    print(json.dumps(quality_summary, indent=2, default=str))

    print("\n" + "-" * 80)
    print("A3: Life Expectancy IQR outlier bounds — confirm no longer blown out")
    print("-" * 80)
    life_expectancy_outliers = next(
        o for o in quality_summary["quality"]["outliers"] if o["column"] == "Life Expectancy"
    )
    print(json.dumps(life_expectancy_outliers, indent=2))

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
    print("A2: FILTERED QUERY - avg Happiness Score by Region, Year >= 2020, Region in (Western Europe, North America and ANZ)")
    print("=" * 80)
    filtered_result = run_filtered_query(
        connection,
        metrics={"Happiness Score": "mean"},
        group_by=["Region", "Year"],
        categorical_filters={"Region": ["Western Europe", "North America and ANZ"]},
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
