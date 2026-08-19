import type { Config, Layout } from "plotly.js";
import Plotly from "plotly.js-dist-min";
import { CATEGORICAL, chartChrome } from "./colors";

/**
 * Shared Plotly layout chrome (surface color, recessive gridlines/axes,
 * consistent font) so every chart reads as one system rather than each
 * picking its own defaults. Chart-specific fields (titles, axis labels,
 * traces) are merged on top by each component.
 *
 * Called fresh on every render (like every chart's `layout` prop already
 * is) so `chartChrome()` -- literal hex, not `var()`, since Plotly can't
 * resolve custom properties -- always reflects the live theme.
 */
export function baseLayout(): Partial<Layout> {
  const chrome = chartChrome();
  return {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: {
      family: "-apple-system, BlinkMacSystemFont, SF Pro Text, Segoe UI, Inter, sans-serif",
      color: chrome.textSecondary,
      size: 13,
    },
    colorway: [...CATEGORICAL],
    margin: { l: 62, r: 36, t: 30, b: 54 },
    hovermode: "closest",
    hoverlabel: {
      bgcolor: "rgba(29,29,31,0.94)",
      bordercolor: "rgba(255,255,255,0.14)",
      font: {
        family: "-apple-system, BlinkMacSystemFont, SF Pro Text, Segoe UI, Inter, sans-serif",
        color: "#f5f5f7",
        size: 13,
      },
      align: "left",
    },
    xaxis: {
      gridcolor: chrome.gridline,
      linecolor: chrome.axisLine,
      zerolinecolor: chrome.gridline,
      // textSecondary (not the weaker textMuted) and an explicit size --
      // axis tick labels are load-bearing content (column/category names),
      // not decoration, so they get real contrast and a readable size.
      tickfont: { color: chrome.textSecondary, size: 12.5 },
      title: { font: { color: chrome.textPrimary, size: 13.5 }, standoff: 12 },
      showline: false,
      ticks: "",
    },
    yaxis: {
      gridcolor: chrome.gridline,
      linecolor: chrome.axisLine,
      zerolinecolor: chrome.gridline,
      tickfont: { color: chrome.textSecondary, size: 12.5 },
      title: { font: { color: chrome.textPrimary, size: 13.5 }, standoff: 12 },
      showline: false,
      ticks: "",
    },
    legend: {
      font: { color: chrome.textSecondary, size: 12.5 },
      bgcolor: "rgba(0,0,0,0)",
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
  displayModeBar: "hover",
  scrollZoom: false,
  modeBarButtonsToRemove: ["lasso2d", "select2d"],
  toImageButtonOptions: { format: "png", filename: "chart" },
  modeBarButtonsToAdd: [DOWNLOAD_SVG_BUTTON],
};
