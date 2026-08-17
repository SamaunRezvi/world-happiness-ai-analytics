import type { Config, Layout } from "plotly.js";
import Plotly from "plotly.js-dist-min";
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

/**
 * The built-in camera/download modebar button already exports PNG
 * (`toImageButtonOptions`). Task C4 also asks for SVG export per chart --
 * Plotly has no second built-in button for a second format, so this adds
 * one custom modebar button that calls the same `Plotly.downloadImage`
 * API with `format: "svg"`. Applied globally (every chart gets both
 * formats) rather than only on the AI Assistant tab's chart.
 */
const DOWNLOAD_SVG_BUTTON = {
  name: "downloadSvg",
  title: "Download plot as SVG",
  icon: {
    width: 24,
    height: 24,
    path: "M12 3v10.59l3.29-3.3 1.42 1.42L12 16.41l-4.71-4.7 1.42-1.42L11 12.59V3zM5 19h14v2H5z",
  },
  click: (graphDiv: Plotly.PlotlyHTMLElement) => {
    void Plotly.downloadImage(graphDiv, { format: "svg", filename: "chart", width: 900, height: 500 });
  },
};

export const PLOT_CONFIG: Partial<Config> = {
  responsive: true,
  displaylogo: false,
  modeBarButtonsToRemove: ["lasso2d", "select2d"],
  toImageButtonOptions: { format: "png", filename: "chart" },
  modeBarButtonsToAdd: [DOWNLOAD_SVG_BUTTON],
};
