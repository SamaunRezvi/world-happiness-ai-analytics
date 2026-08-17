"""Explicit, documented cleaning steps for the World Happiness dataset (Task A3).

Every transformation here is applied deliberately and logged -- per CLAUDE.md
standing rule 2 ("no hardcoded data or fake results") and the project note
"document these, don't silently fix" -- so cleaning decisions are visible,
reproducible, and citable in the written report (Section 5: Task A).

Five cleaning steps are implemented:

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
5. ``normalize_gdp_per_capita_scale`` -- reconciles a scale mismatch where
   2020/2021/2023 report ``GDP per Capita`` as WHR's raw "Logged GDP per
   capita" (natural log of real GDP per capita, ~5.5-11.7) while
   2015-2019/2022 report a regression-derived "contribution to happiness
   score" on an unrelated ~0-2.2 scale. See the ASSUMPTION note on
   ``normalize_gdp_per_capita_scale`` for the reference-country validation
   and the fitted linear transform used.

Missing numeric values (1-2 rows per metric column) are deliberately **not**
imputed here -- see the module docstring rationale in ``quality.py``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import pandas as pd
from scipy import stats as scipy_stats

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

# --------------------------------------------------------------------------
# GDP per Capita scale reconciliation
# --------------------------------------------------------------------------
# Discovered while building Task C charts (a suspicious zigzag in the
# time-series chart and a bimodal, disconnected scatter cloud): per-year
# MIN/MAX of "GDP per Capita" showed two incompatible scales, the same
# structural pattern as Life Expectancy:
#   2015: [0.0, 1.69]  2016: [0.0, 1.82]  2017: [0.0, 1.87]
#   2018: [0.0, 2.10]  2019: [0.0, 1.68]  2022: [0.0, 2.21]
#   2020: [6.49, 11.45]  2021: [6.64, 11.65]  2023: [5.53, 11.66]
#
# Investigation (not assumed -- tested against reference countries with
# well-documented real-world GDP per capita, PPP-adjusted):
#   Country       known ln(GDP PPP)   2020-2023 "high" mean   diff
#   Luxembourg          11.678               11.586           0.09
#   Singapore           11.493               11.485           0.01
#   Ireland              11.503               11.343           0.16
#   Norway               11.082               11.076           0.01
#   Switzerland          11.184               11.087           0.10
#   United States        11.051               10.999           0.05
#   Denmark              10.968               10.890           0.08
#   Burundi               6.620                6.564           0.06
#   Niger                 7.090                7.010           0.08
#   Sierra Leone          7.438                7.366           0.07
# The 2020/2021/2023 "high" range matches ln(real-world GDP per capita,
# PPP-adjusted) to within ~0.2 across a ~5-log-unit span from the poorest
# to the richest country in the dataset -- this is WHR's raw "Logged GDP
# per capita" variable, not a normalized index. The 2015-2019/2022 "low"
# range (~0-2.2) does NOT match ln(GDP) directly, but a per-country
# average of the low-range years correlates with the same country's
# average of the high-range years at R^2 = 0.97 (n=153 countries present
# in both) -- i.e. it is WHR's *separate* "Explained by: GDP per capita"
# regression-contribution variable (rich country -> high contribution,
# poor country -> low contribution), which is correlated with but not
# equal to logged GDP.
GDP_PER_CAPITA_COLUMN = "GDP per Capita"

# Every "contribution" value in the dataset is < 2.21; every native
# "Logged GDP per capita" value is > 5.52 -- a threshold anywhere between
# separates the two cleanly (same style as LIFE_EXPECTANCY_RAW_YEARS_THRESHOLD).
GDP_PER_CAPITA_ALREADY_LOGGED_THRESHOLD = 4.0

# Minimum number of countries with data in both scales required before
# trusting a fitted transform -- below this, the fit is not reliable
# enough to apply and the step becomes a documented no-op instead of a
# forced fix (per the "verify before fixing" rule used for Corruption
# Perception).
GDP_PER_CAPITA_MIN_MATCHED_COUNTRIES = 30

# ASSUMPTION -- quote verbatim in the report (Task A section + limitations):
# We convert every "contribution" year (2015-2019, 2022) onto the native
# "Logged GDP per capita" scale used by 2020/2021/2023, via a linear
# transform fitted at runtime, SEPARATELY PER YEAR (not a hardcoded
# literal, and not one pooled dataset-wide fit -- logged by
# normalize_gdp_per_capita_scale on every run). Each contribution year is
# regressed against the same fixed set of native-scale countries (their
# mean across 2020/2021/2023); a first attempt using one fit pooled across
# all six contribution years was tried and rejected because it
# systematically overshot 2022 specifically (e.g. produced a Denmark value
# of ~12.18, above the dataset's actual observed max of 11.66) -- WHR's
# regression coefficient for this variable evidently drifts year to year,
# and 2022 in particular sits on a visibly different raw scale than
# 2015-2019 even before conversion (its own countries already read ~40%
# higher pre-transform). Per-year fits correct for this and were verified
# to bring 2022's reference-country values back in line with 2021/2023.
# This is still a genuine limitation, not a formality: WHR's own
# per-year coefficient is not published alongside this derived CSV and
# cannot be reproduced exactly, and every fit relies on cross-year country
# matching (the native reference years aren't the same calendar year as
# the contribution year being corrected), so real year-over-year GDP
# growth is folded into each fit rather than isolated from it. Per-year
# R^2 ranged 0.94-0.98 across the six contribution years at the time this
# was written. The result should be read as "GDP per capita, log scale,
# dataset-consistent" for this project, not WHR's official per-year
# "Explained by: GDP" figure.
GDP_PER_CAPITA_NOTE = (
    "Logged GDP per capita (natural log of real GDP per capita, "
    "PPP-adjusted), NOT raw dollars and NOT currency -- never prefix with "
    "\"$\" or format as currency. Source mixed a native log-GDP "
    "representation (2020/2021/2023) with a regression-derived "
    "'contribution to happiness score' representation on an unrelated "
    "~0-2.2 scale (2015-2019/2022); the contribution-scale rows were "
    "converted onto the log-GDP scale via a linear transform fitted at "
    "runtime, separately for each contribution year, against countries "
    "with native-scale data (R^2 ~= 0.94-0.98 per year). See cleaning.py "
    "normalize_gdp_per_capita_scale for the investigation, the exact "
    "transform, and its limitations."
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
    gdp_per_capita_rows_rescaled: int = 0
    gdp_per_capita_fits_by_year: dict = field(default_factory=dict)
    gdp_per_capita_before: dict = field(default_factory=dict)
    gdp_per_capita_after: dict = field(default_factory=dict)
    gdp_per_capita_reference_validation: dict = field(default_factory=dict)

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
            "gdp_per_capita": {
                "rows_rescaled": self.gdp_per_capita_rows_rescaled,
                "fits_by_year": self.gdp_per_capita_fits_by_year,
                "before": self.gdp_per_capita_before,
                "after": self.gdp_per_capita_after,
                "reference_country_validation": self.gdp_per_capita_reference_validation,
                "note": GDP_PER_CAPITA_NOTE,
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


# Countries with well-documented, stable real-world GDP per capita
# (PPP-adjusted) spanning the full richest-to-poorest range in this
# dataset -- used to validate the fitted transform against known figures,
# not just internal self-consistency.
GDP_PER_CAPITA_REFERENCE_COUNTRIES = (
    "Luxembourg", "Singapore", "Ireland", "Norway", "Switzerland",
    "United States", "Denmark", "Burundi", "Niger", "Malawi",
    "Sierra Leone", "South Sudan", "Central African Republic",
)


def normalize_gdp_per_capita_scale(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Convert contribution-scale ``GDP per Capita`` rows onto the log-GDP scale.

    See the ``GDP_PER_CAPITA_NOTE`` / ASSUMPTION comment above for the full
    investigation and rationale. In short: rows below
    ``GDP_PER_CAPITA_ALREADY_LOGGED_THRESHOLD`` are WHR's regression-derived
    "contribution to happiness score" (2015-2019, 2022), not the "Logged
    GDP per capita" value used natively in 2020/2021/2023.

    A linear transform (``high = slope * low + intercept``) is fitted **per
    contribution-scale year**, not once across the whole dataset: an
    initial single dataset-wide fit was tried first, but it systematically
    overshot 2022 (e.g. produced a Denmark value of ~12.18, above the
    dataset's actual observed max of 11.66) -- confirming that WHR's
    regression coefficient for this variable drifts year to year (each
    contribution year has its own slope against the native scale), so one
    pooled fit smooths over real per-year structure rather than modeling
    it. Fitting each contribution year separately against the countries
    with native-scale data corrects for that per-year drift and was
    verified to bring 2022's reference-country values back in line with
    its 2021/2023 neighbors. Missing values are left as NaN (not imputed),
    consistent with the rest of this module.

    Args:
        df: Input DataFrame with ``GDP per Capita``, ``Country``, and
            ``Year`` columns.

    Returns:
        A tuple of (cleaned DataFrame, stats dict with before/after
        distribution stats, the fitted slope/intercept/R^2 per year, and a
        reference-country validation table).
    """
    column = GDP_PER_CAPITA_COLUMN
    before_stats = _distribution_stats(df[column])

    is_numeric = df[column].notna()
    low_mask = is_numeric & (df[column] < GDP_PER_CAPITA_ALREADY_LOGGED_THRESHOLD)
    high_mask = is_numeric & (df[column] >= GDP_PER_CAPITA_ALREADY_LOGGED_THRESHOLD)
    rows_rescaled = int(low_mask.sum())

    # A single, stable native-scale reference per country (averaged across
    # all high-scale years) -- each contribution year is fit against this
    # same reference so the fits are comparable across years.
    high_by_country = df.loc[high_mask].groupby("Country")[column].mean()

    cleaned = df.copy()
    fits: dict[int, dict] = {}
    for year in sorted(df.loc[low_mask, "Year"].unique()):
        year_mask = low_mask & (df["Year"] == year)
        low_by_country = df.loc[year_mask].groupby("Country")[column].mean()
        matched = pd.concat([low_by_country.rename("low"), high_by_country.rename("high")], axis=1).dropna()
        n_matched = len(matched)

        if n_matched < GDP_PER_CAPITA_MIN_MATCHED_COUNTRIES:
            fits[int(year)] = {"slope": None, "intercept": None, "r_squared": None, "n": n_matched}
            continue

        fit = scipy_stats.linregress(matched["low"], matched["high"])
        slope, intercept, r_squared = float(fit.slope), float(fit.intercept), float(fit.rvalue) ** 2
        fits[int(year)] = {"slope": slope, "intercept": intercept, "r_squared": r_squared, "n": n_matched}
        cleaned.loc[year_mask, column] = slope * cleaned.loc[year_mask, column] + intercept

    after_stats = _distribution_stats(cleaned[column])

    # Reference-country validation: for each well-documented country,
    # compare its post-transform contribution-year mean against its own
    # native log-GDP-year mean (self-consistency) -- both should now sit in
    # the same ballpark, and both should sit near ln(known real-world GDP
    # per capita, PPP-adjusted).
    reference_validation: dict[str, dict] = {}
    for country in GDP_PER_CAPITA_REFERENCE_COUNTRIES:
        transformed_low = cleaned.loc[low_mask & (df["Country"] == country), column]
        native_high = cleaned.loc[high_mask & (df["Country"] == country), column]
        if transformed_low.empty and native_high.empty:
            continue
        reference_validation[country] = {
            "transformed_contribution_years_mean": round(float(transformed_low.mean()), 3)
            if not transformed_low.empty
            else None,
            "native_log_gdp_years_mean": round(float(native_high.mean()), 3) if not native_high.empty else None,
        }

    logger.info(
        "GDP per Capita scale normalization: %d rows in contribution-scale "
        "format (< %.1f) rescaled via a per-year linear fit against %d "
        "native-scale countries: %s. Before: mean=%s median=%s min=%s "
        "max=%s. After: mean=%s median=%s min=%s max=%s. Reference "
        "validation: %s",
        rows_rescaled,
        GDP_PER_CAPITA_ALREADY_LOGGED_THRESHOLD,
        len(high_by_country),
        fits,
        before_stats["mean"], before_stats["median"], before_stats["min"], before_stats["max"],
        after_stats["mean"], after_stats["median"], after_stats["min"], after_stats["max"],
        reference_validation,
    )

    stats = {
        "rows_rescaled": rows_rescaled,
        "fits_by_year": fits,
        "before": before_stats,
        "after": after_stats,
        "reference_validation": reference_validation,
    }
    return cleaned, stats


def clean_dataset(df: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    """Run the full cleaning pipeline: region, country, Life Expectancy scale,
    Corruption Perception direction, then GDP per Capita scale.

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
    gdp_cleaned, gdp_stats = normalize_gdp_per_capita_scale(corruption_cleaned)

    report = CleaningReport(
        rows_before=rows_before,
        rows_after=len(gdp_cleaned),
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
        gdp_per_capita_rows_rescaled=gdp_stats["rows_rescaled"],
        gdp_per_capita_fits_by_year=gdp_stats["fits_by_year"],
        gdp_per_capita_before=gdp_stats["before"],
        gdp_per_capita_after=gdp_stats["after"],
        gdp_per_capita_reference_validation=gdp_stats["reference_validation"],
    )

    return gdp_cleaned, report
