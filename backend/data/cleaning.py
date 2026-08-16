"""Explicit, documented cleaning steps for the World Happiness dataset (Task A3).

Every transformation here is applied deliberately and logged -- per CLAUDE.md
standing rule 2 ("no hardcoded data or fake results") and the project note
"document these, don't silently fix" -- so cleaning decisions are visible,
reproducible, and citable in the written report (Section 5: Task A).

Two cleaning steps are implemented:

1. ``normalize_regions`` -- collapses near-duplicate ``Region`` labels caused
   by (a) inconsistent spelling across source years and (b) a genuine
   taxonomy change where the source merged "North America" and "Australia
   and New Zealand" into a single "North America and ANZ" category from
   2017 onward.
2. ``normalize_countries`` -- strips a trailing "*" footnote marker used by
   the 2022 source year, reconciles country-name spelling drift across
   years (e.g. renamed/re-spelled countries), and drops a single corrupt
   placeholder row that carries no usable data.

Missing numeric values (1-2 rows per metric column) are deliberately **not**
imputed here -- see the module docstring rationale in ``quality.py``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import pandas as pd

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Region normalization
# --------------------------------------------------------------------------
# Split into two categories for transparency in the report:
#
# (a) Pure spelling/wording variants of the same region -- safe text fixes.
#     Canonical form chosen by majority representation (the label used in
#     more rows across the dataset), so the choice is data-driven rather
#     than a subjective pick.
# (b) A genuine regional-taxonomy change in the source: 2015-2016 used
#     separate "North America" and "Australia and New Zealand" categories
#     for the same 4 countries (Canada, United States, Australia, New
#     Zealand); from 2017 onward the source merged them into a single
#     "North America and ANZ" category. Verified by cross-checking
#     Country x Year x Region -- the same 4 countries appear under all
#     three labels, never split differently within a year. Consolidating
#     to one label across all years keeps time-series/groupby aggregations
#     from silently fragmenting a single region into three buckets.
REGION_NORMALIZATION_MAP: dict[str, str] = {
    # (a) spelling/wording variants -> majority-vote canonical label
    "Eastern Asia": "East Asia",
    "Middle East and Northern Africa": "Middle East and North Africa",
    "Southern Asia": "South Asia",
    "Southeastern Asia": "Southeast Asia",
    # (b) taxonomy consolidation -> same 4 countries, pre-2017 split labels
    "North America": "North America and ANZ",
    "Australia and New Zealand": "North America and ANZ",
}

# --------------------------------------------------------------------------
# Country normalization
# --------------------------------------------------------------------------
# The 2022 source year appended a trailing "*" footnote marker to 21
# country names (e.g. "Kuwait*", "Rwanda*"). Verified that stripping "*"
# from every one of these produces an exact match against an existing
# non-starred country name, EXCEPT "Eswatini, Kingdom of*", which combines
# the footnote marker with a full renaming -- handled by the explicit map
# below (applied after stripping the marker).
COUNTRY_FOOTNOTE_MARKER = "*"

# Spelling/naming drift across source years for the same country/territory.
# Canonical form chosen by majority representation across years (same
# rule as region normalization), not a political statement.
COUNTRY_NORMALIZATION_MAP: dict[str, str] = {
    "Czechia": "Czech Republic",  # 2 years (2022-2023) vs 7 years "Czech Republic"
    "Turkiye": "Turkey",  # 1 year (2023) vs 8 years "Turkey"
    "Northern Cyprus": "North Cyprus",  # 2 years vs 6 years "North Cyprus"
    "State of Palestine": "Palestinian Territories",  # 1 year vs 8 years
    "Eswatini, Kingdom of": "Eswatini",  # renamed + footnote-marked in 2022 only
}

# A single row in the 2022 data has Country == "xx" and every other column
# NULL (including Year-adjacent metrics and Region). It matches no real
# ISO country/territory and carries zero analyzable data -- almost
# certainly a corrupted/placeholder row from source merging. Dropped
# rather than silently left in, since it would otherwise inflate the
# distinct-country count and appear as a phantom category in any
# country-based chart or filter.
INVALID_COUNTRY_VALUES = {"xx"}


@dataclass
class CleaningReport:
    """Before/after metrics for the cleaning pipeline, for the report and UI."""

    rows_before: int
    rows_after: int
    region_distinct_before: int
    region_distinct_after: int
    region_labels_normalized: dict[str, str] = field(default_factory=dict)
    region_rows_affected: int = 0
    country_distinct_before: int = 0
    country_distinct_after: int = 0
    country_footnote_markers_stripped: int = 0
    country_labels_normalized: dict[str, str] = field(default_factory=dict)
    country_rows_affected: int = 0
    invalid_rows_dropped: int = 0
    invalid_row_values: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Return a JSON-serializable dict representation."""
        return {
            "rows_before": self.rows_before,
            "rows_after": self.rows_after,
            "region": {
                "distinct_before": self.region_distinct_before,
                "distinct_after": self.region_distinct_after,
                "labels_normalized": self.region_labels_normalized,
                "rows_affected": self.region_rows_affected,
            },
            "country": {
                "distinct_before": self.country_distinct_before,
                "distinct_after": self.country_distinct_after,
                "footnote_markers_stripped": self.country_footnote_markers_stripped,
                "labels_normalized": self.country_labels_normalized,
                "rows_affected": self.country_rows_affected,
            },
            "invalid_rows_dropped": self.invalid_rows_dropped,
            "invalid_row_values": self.invalid_row_values,
        }


def normalize_regions(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Collapse near-duplicate ``Region`` labels to a canonical form.

    Missing regions (``NaN``) are left untouched -- they are a documented,
    separate data quality issue (28 rows with no region in source), not a
    naming inconsistency.

    Args:
        df: Input DataFrame with a ``Region`` column.

    Returns:
        A tuple of (cleaned DataFrame, stats dict with before/after counts,
        the subset of the mapping actually applied, and rows affected).
    """
    distinct_before = df["Region"].nunique(dropna=True)

    applied_map = {k: v for k, v in REGION_NORMALIZATION_MAP.items() if k in df["Region"].unique()}
    rows_affected = int(df["Region"].isin(applied_map.keys()).sum())

    cleaned = df.copy()
    cleaned["Region"] = cleaned["Region"].replace(applied_map)

    distinct_after = cleaned["Region"].nunique(dropna=True)

    logger.info(
        "Region normalization: %d distinct labels -> %d (%d rows remapped via %s)",
        distinct_before,
        distinct_after,
        rows_affected,
        applied_map,
    )

    stats = {
        "distinct_before": distinct_before,
        "distinct_after": distinct_after,
        "labels_normalized": applied_map,
        "rows_affected": rows_affected,
    }
    return cleaned, stats


def normalize_countries(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Strip footnote markers, reconcile naming drift, and drop invalid rows.

    Args:
        df: Input DataFrame with a ``Country`` column.

    Returns:
        A tuple of (cleaned DataFrame, stats dict covering footnote-marker
        stripping, name normalization, and invalid-row removal).
    """
    distinct_before = df["Country"].nunique(dropna=True)

    cleaned = df.copy()

    footnote_mask = cleaned["Country"].str.endswith(COUNTRY_FOOTNOTE_MARKER, na=False)
    footnote_count = int(footnote_mask.sum())
    cleaned.loc[footnote_mask, "Country"] = cleaned.loc[footnote_mask, "Country"].str.rstrip(
        COUNTRY_FOOTNOTE_MARKER
    )

    applied_map = {k: v for k, v in COUNTRY_NORMALIZATION_MAP.items() if k in cleaned["Country"].unique()}
    rename_rows_affected = int(cleaned["Country"].isin(applied_map.keys()).sum())
    cleaned["Country"] = cleaned["Country"].replace(applied_map)

    invalid_mask = cleaned["Country"].isin(INVALID_COUNTRY_VALUES)
    invalid_values = sorted(cleaned.loc[invalid_mask, "Country"].unique().tolist())
    invalid_count = int(invalid_mask.sum())
    cleaned = cleaned.loc[~invalid_mask].reset_index(drop=True)

    distinct_after = cleaned["Country"].nunique(dropna=True)

    logger.info(
        "Country normalization: %d distinct names -> %d "
        "(%d footnote markers stripped, %d rows renamed via %s, %d invalid rows dropped: %s)",
        distinct_before,
        distinct_after,
        footnote_count,
        rename_rows_affected,
        applied_map,
        invalid_count,
        invalid_values,
    )

    stats = {
        "distinct_before": distinct_before,
        "distinct_after": distinct_after,
        "footnote_markers_stripped": footnote_count,
        "labels_normalized": applied_map,
        "rows_affected": rename_rows_affected,
        "invalid_rows_dropped": invalid_count,
        "invalid_row_values": invalid_values,
    }
    return cleaned, stats


def clean_dataset(df: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    """Run the full cleaning pipeline (region, then country normalization).

    Args:
        df: Raw DataFrame as loaded from the source CSV.

    Returns:
        A tuple of (cleaned DataFrame, ``CleaningReport`` documenting every
        transformation applied).
    """
    rows_before = len(df)

    region_cleaned, region_stats = normalize_regions(df)
    country_cleaned, country_stats = normalize_countries(region_cleaned)

    report = CleaningReport(
        rows_before=rows_before,
        rows_after=len(country_cleaned),
        region_distinct_before=region_stats["distinct_before"],
        region_distinct_after=region_stats["distinct_after"],
        region_labels_normalized=region_stats["labels_normalized"],
        region_rows_affected=region_stats["rows_affected"],
        country_distinct_before=country_stats["distinct_before"],
        country_distinct_after=country_stats["distinct_after"],
        country_footnote_markers_stripped=country_stats["footnote_markers_stripped"],
        country_labels_normalized=country_stats["labels_normalized"],
        country_rows_affected=country_stats["rows_affected"],
        invalid_rows_dropped=country_stats["invalid_rows_dropped"],
        invalid_row_values=country_stats["invalid_row_values"],
    )

    return country_cleaned, report
