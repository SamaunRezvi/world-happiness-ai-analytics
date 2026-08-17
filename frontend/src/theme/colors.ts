/**
 * Validated color palette (light mode), from the dataviz skill's reference
 * instance (dataviz/references/palette.md). Categorical hues are assigned
 * in the documented fixed order -- never re-ordered per chart, so a
 * series' color stays stable across the dashboard regardless of which
 * charts are visible.
 *
 * Single source of truth for chart colors: Plotly configs (JS) read hex
 * directly from here; components import the same values for legend
 * swatches, so nothing drifts between the two.
 */

/** Fixed-order categorical hues. Slot order is the CVD-safety mechanism -- never reorder. */
export const CATEGORICAL = [
  "#2a78d6", // 1 blue
  "#eb6834", // 2 orange
  "#1baf7a", // 3 aqua
  "#eda100", // 4 yellow
  "#e87ba4", // 5 magenta
  "#008300", // 6 green
  "#4a3aa7", // 7 violet
  "#e34948", // 8 red
] as const;

/** Sequential single-hue ramp (blue, light -> dark) for magnitude encodings (choropleth). */
export const SEQUENTIAL_BLUE = [
  "#cde2fb",
  "#b7d3f6",
  "#9ec5f4",
  "#86b6ef",
  "#6da7ec",
  "#5598e7",
  "#3987e5",
  "#2a78d6",
  "#256abf",
  "#1c5cab",
  "#184f95",
  "#104281",
  "#0d366b",
] as const;

/** Diverging blue<->red pair with a neutral gray midpoint, for correlation (-1..+1). */
export const DIVERGING = {
  negative: "#2a78d6",
  neutral: "#f0efec",
  positive: "#e34948",
} as const;

/** Chart chrome & ink tokens (light mode only -- no dark-mode toggle in this build). */
export const CHROME = {
  surface: "#fcfcfb",
  pagePlane: "#f9f9f7",
  textPrimary: "#0b0b0b",
  textSecondary: "#52514e",
  textMuted: "#898781",
  gridline: "#e1e0d9",
  axisLine: "#c3c2b7",
  border: "rgba(11,11,11,0.10)",
} as const;

/** Status colors -- reserved, never reused as a categorical series color. */
export const STATUS = {
  good: "#0ca30c",
  warning: "#fab219",
  serious: "#ec835a",
  critical: "#d03b3b",
} as const;
