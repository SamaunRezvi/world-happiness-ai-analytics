"""Explicit, documented cleaning steps for the World Happiness dataset (Task A3).

Every transformation here is applied deliberately and logged -- per CLAUDE.md
standing rule 2 ("no hardcoded data or fake results") and the project note
"document these, don't silently fix" -- so cleaning decisions are visible,
reproducible, and citable in the written report (Section 5: Task A).

Four cleaning steps are implemented:

1. ``normalize_regions`` -- collapses near-duplicate ``Region`` labels caused
   by (a) inconsistent spelling across source years and (b) a genuine
   taxonomy change where the source merged "North America" and "Australia
   and New Zealand" into a single "North America and ANZ" category from
   2017 onward.
2. ``normalize_countries`` -- strips a trailing "*" footnote marker used by
   the 2022 source year, reconciles country-name spelling drift across
   years (e.g. renamed/re-spelled countries), and drops a single corrupt
   placeholder row that carries no usable data.
3. ``normalize_life_expectancy`` -- reconciles a scale mismatch where
   2020/2021/2023 report ``Life Expectancy`` in raw years (~45-85) while
   2015-2019/2022 report it as a 0-1 normalized index. See the ASSUMPTION
   note on ``normalize_life_expectancy`` for the exact, deliberately
   simplified rescaling method used and why -- this must be quoted
   verbatim in the report's Task A section and limitations section.
4. ``normalize_corruption_perception_direction`` -- reconciles a *direction*
   flip (not a scale flip) where 2020/2021/2023 report ``Corruption
   Perception`` with the opposite polarity from every other year: verified
   against countries with well-known, stable real-world corruption levels
   (Denmark/Finland vs. Venezuela/Afghanistan) -- see the ASSUMPTION note
   on ``normalize_corruption_perception_direction``.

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

# --------------------------------------------------------------------------
# Life Expectancy scale reconciliation
# --------------------------------------------------------------------------
# Per-year MIN/MAX of "Life Expectancy" showed two incompatible scales:
#   2015: [0.0, 1.03]   2016: [0.0, 0.95]   2017: [0.0, 0.95]
#   2018: [0.0, 1.03]   2019: [0.0, 1.14]   2022: [0.0, 0.94]
#   2020: [45.2, 76.8]  2021: [48.5, 77.0]  2023: [51.5, 77.3]
# 2015-2019 and 2022 use WHR's usual 0-1 "normalized contribution to
# happiness" index; 2020/2021/2023 report literal life expectancy in
# years. A single fixed threshold cleanly separates the two: every
# normalized-index value in the dataset is < 1.15, every raw-years value
# is > 45, so any threshold in between works.
LIFE_EXPECTANCY_RAW_YEARS_THRESHOLD = 5.0

# ASSUMPTION -- quote verbatim in the report (Task A section + limitations):
# We do not attempt to reproduce the World Happiness Report's original
# years -> index formula, because that formula depends on a benchmark
# constant (WHR historically used a fixed reference life expectancy) that
# is not published alongside this derived dataset and cannot be verified.
# Instead, every raw-years row is divided by the maximum raw-years value
# observed in THIS dataset (computed at runtime, not a hardcoded literal --
# logged by normalize_life_expectancy on every run so it always reflects
# the actual data; observed to be 77.28, from a 2023 row, at the time this
# was written). This produces an internally consistent 0-1 scale across
# all 9 years and resolves the bimodal mean/median split, but the result
# is a dataset-relative rescale, not WHR's official life-expectancy
# contribution score -- it should be read as a "normalized life
# expectancy index (0-1)" for this project, not literal WHR methodology.
LIFE_EXPECTANCY_COLUMN = "Life Expectancy"
LIFE_EXPECTANCY_NOTE = (
    "Normalized life expectancy index (0-1 scale), NOT literal years. "
    "Source mixed raw-years (2020/2021/2023) and 0-1 normalized-index "
    "(2015-2019/2022) representations; raw-years rows were rescaled by "
    "dividing by the dataset's observed max raw-years value so the whole "
    "column is on one consistent 0-1 scale. See cleaning.py "
    "normalize_life_expectancy for the exact method and its limitations."
)

# --------------------------------------------------------------------------
# Corruption Perception direction reconciliation
# --------------------------------------------------------------------------
# Discovered via the Task B benchmark: a groupby-by-year query showed
# "Corruption Perception" jump from a population mean of ~0.11-0.15 in
# 2015-2019/2022 to ~0.72-0.73 in 2020/2021/2023 -- initially suspected as
# another Life-Expectancy-style *scale* mismatch, but investigation showed
# it is a *direction* flip instead, confirmed against countries with
# well-known, stable real-world corruption levels:
#
#   Raw values, majority years (2015-19,22) vs flip years (2020,2021,2023):
#     Denmark      0.484,0.444,0.401,0.408,0.410,0.532  |  0.168,0.179,0.196
#     Finland      0.414,0.410,0.383,0.393,0.393,0.534  |  0.195,0.186,0.182
#     Venezuela    0.111,0.083,0.065,0.052,0.047,0.082  |  0.837,0.827,0.811
#     Afghanistan  0.097,0.071,0.061,0.036,0.025,0.005  |  0.934,0.924,0.847
#
# In the majority years, low-real-world-corruption countries (Denmark,
# Finland) score HIGH (~0.4-0.53) and high-real-world-corruption countries
# (Venezuela, Afghanistan) score LOW (~0.03-0.11) -- i.e. the raw column is
# really an inverted "trust / absence of corruption" index (higher = less
# corrupt), which matches the World Happiness Report's actual, if
# confusingly named, "Perceptions of corruption" variable. In
# 2020/2021/2023 this reverses: Denmark/Finland score LOW (~0.17-0.20) and
# Venezuela/Afghanistan score HIGH (~0.81-0.93) -- those three years encode
# the literal, non-inverted reading (higher = more corrupt).
#
# ASSUMPTION -- quote verbatim in the report (Task A section + limitations):
# We treat the majority convention (6 of 9 years: 2015-2019, 2022; higher
# value = less perceived corruption) as canonical, since it matches both
# the numerical majority and the WHR's documented variable definition.
# The 3 minority years (2020, 2021, 2023) are corrected with a simple
# `1 - value` transform, which is exact for a value that was already
# bounded to [0, 1] (confirmed: min/max for all three flip years fall
# within [0.08, 0.94]) and a true polarity inversion rather than a
# different measurement scale. This is a directional correction, not a
# distributional one -- the flipped years' absolute levels don't perfectly
# match the majority years' after inversion (e.g. Denmark ~0.81 post-fix
# vs ~0.41 in majority years), so cross-year comparisons on this column
# should be read as "same direction, not perfectly re-scaled."
CORRUPTION_PERCEPTION_COLUMN = "Corruption Perception"
CORRUPTION_PERCEPTION_FLIP_YEARS = {2020, 2021, 2023}
CORRUPTION_PERCEPTION_NOTE = (
    "Direction-corrected: 2020/2021/2023 originally used the opposite "
    "polarity from every other year (verified against countries with "
    "stable, well-known real-world corruption levels) and were inverted "
    "via 1 - value to match. Higher value = LESS perceived corruption "
    "(more trust), consistent across all years after this fix -- but the "
    "correction is directional only, not a full distributional rescale. "
    "See cleaning.py normalize_corruption_perception_direction for the "
    "investigation and its limitations."
)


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
    life_expectancy_raw_max_years: float | None = None
    life_expectancy_rows_rescaled: int = 0
    life_expectancy_before: dict = field(default_factory=dict)
    life_expectancy_after: dict = field(default_factory=dict)
    corruption_perception_rows_inverted: int = 0
    corruption_perception_before: dict = field(default_factory=dict)
    corruption_perception_after: dict = field(default_factory=dict)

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
            "life_expectancy": {
                "raw_max_years_used_as_divisor": self.life_expectancy_raw_max_years,
                "rows_rescaled": self.life_expectancy_rows_rescaled,
                "before": self.life_expectancy_before,
                "after": self.life_expectancy_after,
                "note": LIFE_EXPECTANCY_NOTE,
            },
            "corruption_perception": {
                "flip_years": sorted(CORRUPTION_PERCEPTION_FLIP_YEARS),
                "rows_inverted": self.corruption_perception_rows_inverted,
                "before": self.corruption_perception_before,
                "after": self.corruption_perception_after,
                "note": CORRUPTION_PERCEPTION_NOTE,
            },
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


def _distribution_stats(series: pd.Series) -> dict:
    """Compute mean/median/min/max for a numeric series, dropping NaN."""
    non_null = series.dropna()
    if non_null.empty:
        return {"mean": None, "median": None, "min": None, "max": None}
    return {
        "mean": round(float(non_null.mean()), 4),
        "median": round(float(non_null.median()), 4),
        "min": round(float(non_null.min()), 4),
        "max": round(float(non_null.max()), 4),
    }


def normalize_life_expectancy(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Rescale raw-years ``Life Expectancy`` rows onto the dataset's 0-1 index scale.

    See the ``LIFE_EXPECTANCY_NOTE`` / ASSUMPTION comment above for the full
    rationale. In short: rows with a value above
    ``LIFE_EXPECTANCY_RAW_YEARS_THRESHOLD`` are in raw years, not the 0-1
    normalized index used elsewhere in the column; they are divided by the
    maximum raw-years value observed in the dataset so the whole column
    ends up on one consistent 0-1 scale. Missing values are left as NaN
    (not imputed), consistent with the rest of this module.

    Args:
        df: Input DataFrame with a ``Life Expectancy`` column.

    Returns:
        A tuple of (cleaned DataFrame, stats dict with before/after
        distribution stats, the raw-max divisor used, and rows rescaled).
    """
    column = LIFE_EXPECTANCY_COLUMN
    before_stats = _distribution_stats(df[column])

    raw_mask = df[column] > LIFE_EXPECTANCY_RAW_YEARS_THRESHOLD
    rows_rescaled = int(raw_mask.sum())

    cleaned = df.copy()
    if rows_rescaled:
        raw_max = float(df.loc[raw_mask, column].max())
        cleaned.loc[raw_mask, column] = cleaned.loc[raw_mask, column] / raw_max
    else:
        raw_max = None

    after_stats = _distribution_stats(cleaned[column])

    logger.info(
        "Life Expectancy scale normalization: %d rows in raw-years format "
        "rescaled by dividing by observed max %.4f years. Before: mean=%s "
        "median=%s min=%s max=%s. After: mean=%s median=%s min=%s max=%s.",
        rows_rescaled,
        raw_max if raw_max is not None else float("nan"),
        before_stats["mean"], before_stats["median"], before_stats["min"], before_stats["max"],
        after_stats["mean"], after_stats["median"], after_stats["min"], after_stats["max"],
    )

    stats = {
        "raw_max_years": raw_max,
        "rows_rescaled": rows_rescaled,
        "before": before_stats,
        "after": after_stats,
    }
    return cleaned, stats


def normalize_corruption_perception_direction(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Invert the flipped-polarity ``Corruption Perception`` years.

    See the ``CORRUPTION_PERCEPTION_NOTE`` / ASSUMPTION comment above for
    the full investigation and rationale. In short: rows from
    ``CORRUPTION_PERCEPTION_FLIP_YEARS`` (2020, 2021, 2023) use the
    opposite polarity from every other year -- confirmed against countries
    with stable, well-known real-world corruption levels -- and are
    corrected with ``1 - value``. Missing values are left as NaN (not
    imputed), consistent with the rest of this module.

    Args:
        df: Input DataFrame with ``Corruption Perception`` and ``Year``
            columns.

    Returns:
        A tuple of (cleaned DataFrame, stats dict with before/after
        distribution stats and rows inverted).
    """
    column = CORRUPTION_PERCEPTION_COLUMN
    before_stats = _distribution_stats(df[column])

    flip_mask = df["Year"].isin(CORRUPTION_PERCEPTION_FLIP_YEARS)
    rows_inverted = int(flip_mask.sum())

    cleaned = df.copy()
    if rows_inverted:
        cleaned.loc[flip_mask, column] = 1 - cleaned.loc[flip_mask, column]

    after_stats = _distribution_stats(cleaned[column])

    logger.info(
        "Corruption Perception direction fix: %d rows (years %s) inverted via "
        "1 - value. Before: mean=%s median=%s min=%s max=%s. "
        "After: mean=%s median=%s min=%s max=%s.",
        rows_inverted,
        sorted(CORRUPTION_PERCEPTION_FLIP_YEARS),
        before_stats["mean"], before_stats["median"], before_stats["min"], before_stats["max"],
        after_stats["mean"], after_stats["median"], after_stats["min"], after_stats["max"],
    )

    stats = {
        "rows_inverted": rows_inverted,
        "before": before_stats,
        "after": after_stats,
    }
    return cleaned, stats


def clean_dataset(df: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    """Run the full cleaning pipeline: region, country, Life Expectancy scale,
    then Corruption Perception direction.

    Args:
        df: Raw DataFrame as loaded from the source CSV.

    Returns:
        A tuple of (cleaned DataFrame, ``CleaningReport`` documenting every
        transformation applied).
    """
    rows_before = len(df)

    region_cleaned, region_stats = normalize_regions(df)
    country_cleaned, country_stats = normalize_countries(region_cleaned)
    life_expectancy_cleaned, life_expectancy_stats = normalize_life_expectancy(country_cleaned)
    corruption_cleaned, corruption_stats = normalize_corruption_perception_direction(life_expectancy_cleaned)

    report = CleaningReport(
        rows_before=rows_before,
        rows_after=len(corruption_cleaned),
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
        life_expectancy_raw_max_years=life_expectancy_stats["raw_max_years"],
        life_expectancy_rows_rescaled=life_expectancy_stats["rows_rescaled"],
        life_expectancy_before=life_expectancy_stats["before"],
        life_expectancy_after=life_expectancy_stats["after"],
        corruption_perception_rows_inverted=corruption_stats["rows_inverted"],
        corruption_perception_before=corruption_stats["before"],
        corruption_perception_after=corruption_stats["after"],
    )

    return corruption_cleaned, report
