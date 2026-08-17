import type { Config, Layout } from "plotly.js";
import { CHROME } from "./colors";

/**
 * Shared Plotly layout chrome (surface color, recessive gridlines/axes,
 * consistent font) so every chart reads as one system rather than each
 * picking its own defaults. Chart-specific fields (titles, axis labels,
 * traces) are merged on top by each component.
 */
export function baseLayout(): Partial<Layout> {
  return {
    paper_bgcolor: CHROME.surface,
    plot_bgcolor: CHROME.surface,
    font: {
      family: "system-ui, -apple-system, Segoe UI, sans-serif",
      color: CHROME.textSecondary,
      size: 12,
    },
    margin: { l: 60, r: 40, t: 40, b: 50 },
    hoverlabel: {
      bgcolor: CHROME.surface,
      bordercolor: CHROME.axisLine,
      font: { color: CHROME.textPrimary, size: 12 },
    },
    xaxis: {
      gridcolor: CHROME.gridline,
      linecolor: CHROME.axisLine,
      zerolinecolor: CHROME.gridline,
      tickfont: { color: CHROME.textMuted },
    },
    yaxis: {
      gridcolor: CHROME.gridline,
      linecolor: CHROME.axisLine,
      zerolinecolor: CHROME.gridline,
      tickfont: { color: CHROME.textMuted },
    },
    legend: {
      font: { color: CHROME.textSecondary },
    },
  };
}

export const PLOT_CONFIG: Partial<Config> = {
  responsive: true,
  displaylogo: false,
  modeBarButtonsToRemove: ["lasso2d", "select2d"],
};
