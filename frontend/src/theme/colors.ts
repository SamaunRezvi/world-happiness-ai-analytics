/**
 * Chart color constants, ported from apple_design_reference.html's design
 * tokens (the approved design system) -- not the earlier CVD-validated
 * dataviz-skill palette this file used before.
 *
 * Important Plotly constraint, confirmed by inspecting rendered SVG output
 * (not assumed): Plotly does NOT resolve CSS custom properties (`var(...)`
 * strings) for its own style properties -- font.color, gridcolor,
 * tickfont.color, marker.color, marker.line.color, geo.landcolor, etc. A
 * `var()` string handed to any of these silently falls back to Plotly's
 * own hardcoded default (its default gridcolor `#eee`, tick color `#444`,
 * marker.line default gray) instead of erroring, which is what made this
 * easy to miss in light mode -- Plotly's defaults happen to look passable
 * on a light background, but are wrong (and in the case of `landcolor`,
 * visibly broken -- light land tiles on a black page) in dark mode. This
 * is unlike plain DOM/React styling (`style={{color: CHROME.textPrimary}}`),
 * where `var()` resolves natively through the browser's normal CSS
 * cascade and needs nothing special.
 *
 * Two colour surfaces follow from this:
 * - `CATEGORICAL` / `SEQUENTIAL_BLUE` / `DIVERGING` / `STATUS`: static hex,
 *   calibrated against the reference's *light*-mode accent (#0071E3) and
 *   verified to still read cleanly on a dark card -- these mark colors
 *   don't need per-theme tuning the way text/gridlines do.
 * - `chartChrome()`: a function (not a constant) returning literal hex for
 *   axis/grid/text/surface, computed fresh from the live `data-theme`
 *   attribute. Chart components call it inside their render body (already
 *   re-evaluated on every render, including the cascade from the
 *   top-level appearance toggle, since nothing in this tree is memoized),
 *   so Plotly always gets a real color for the current theme instead of a
 *   `var()` string it can't use.
 */

/**
 * Categorical series colors. The reference never shows more than two
 * distinguishable series in one chart -- primary (accent blue) and
 * secondary/comparison (a neutral gray-blend, see `.bar.alt` in the
 * reference CSS) -- so slot order matches that: [0] primary, [1]
 * secondary. Slots beyond that reuse the primary accent (a chart with a
 * single extra series, e.g. a drill-down, stays in the same visual
 * family rather than introducing an unreviewed third hue).
 */
export const CATEGORICAL = [
  "#0071E3", // 1 accent blue -- primary series
  "#8E8E93", // 2 neutral gray -- secondary/comparison series (reference's .bar.alt)
  "#0071E3", // 3 (single extra series reuses the primary accent)
  "#8E8E93",
  "#0071E3",
  "#8E8E93",
  "#0071E3",
  "#8E8E93",
] as const;

/**
 * Sequential single-hue ramp for magnitude encodings (choropleth) --
 * the reference's own choropleth mockup is literally the accent blue at
 * varying opacity, so this ramp is a light-to-full interpolation of the
 * same accent hex rather than a separately-designed scale.
 */
export const SEQUENTIAL_BLUE = [
  "#EAF3FD",
  "#D3E6FB",
  "#B7D6F9",
  "#96C2F5",
  "#6FAAF0",
  "#468FEA",
  "#1F76E5",
  "#0071E3",
  "#0058B0",
] as const;

/**
 * Diverging pair for signed values (correlation, comparative diffs).
 * Matches the reference's own correlation-matrix example exactly:
 * positive = accent blue, negative = red, neutral = a near-white gray.
 */
export const DIVERGING = {
  negative: "#D70015",
  neutral: "#F1F2F4",
  positive: "#0071E3",
} as const;

/**
 * Chart chrome for plain DOM/React styling (card titles, captions, table
 * borders) -- `var()` strings resolve natively here through the browser's
 * CSS cascade, so this reacts to the live theme with no extra work. Do
 * NOT pass these into a Plotly `data`/`layout` prop -- use `chartChrome()`
 * below instead (see the module docstring for why).
 */
export const CHROME = {
  surface: "var(--surface)",
  surfaceSecondary: "var(--surface-raised)",
  pagePlane: "var(--bg)",
  textPrimary: "var(--text-primary)",
  textSecondary: "var(--text-secondary)",
  textMuted: "var(--text-tertiary)",
  gridline: "var(--border)",
  axisLine: "var(--border-strong)",
  border: "var(--border)",
} as const;

function isDarkTheme(): boolean {
  if (typeof document === "undefined") return false;
  return document.documentElement.getAttribute("data-theme") === "dark";
}

/**
 * Literal (non-`var()`) chart chrome for the *current* theme, read live
 * from the `data-theme` attribute -- for any color handed to Plotly. Call
 * this fresh inside a chart component's render body (not at module
 * scope), so it re-evaluates on every render, including the cascade
 * triggered by the top-level appearance toggle.
 */
export function chartChrome() {
  const dark = isDarkTheme();
  return dark
    ? {
        surface: "#1C1C1E",
        surfaceSecondary: "#2C2C2E",
        textPrimary: "#F5F5F7",
        textSecondary: "#98989D",
        textMuted: "#6E6E73",
        gridline: "rgba(255,255,255,0.08)",
        axisLine: "rgba(255,255,255,0.14)",
        border: "rgba(255,255,255,0.08)",
      }
    : {
        surface: "#FFFFFF",
        surfaceSecondary: "#F5F5F7",
        textPrimary: "#1D1D1F",
        textSecondary: "#6E6E73",
        textMuted: "#86868B",
        gridline: "rgba(0,0,0,0.07)",
        axisLine: "rgba(0,0,0,0.12)",
        border: "rgba(0,0,0,0.07)",
      };
}

/** Status colors -- reserved, never reused as a categorical series color. */
export const STATUS = {
  good: "#248A3D",
  warning: "#C77700",
  serious: "#C77700",
  critical: "#D70015",
} as const;
