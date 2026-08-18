import geoAssets from "plotly.js/dist/plotly-geo-assets.js";
import Plotly from "plotly.js-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";

declare global {
  interface Window {
    PlotlyGeoAssets?: { topojson: Record<string, unknown> };
  }
}

// Keep geographic charts self-contained: Plotly otherwise fetches this
// topology from its public CDN, which breaks in offline/restricted deployments.
window.PlotlyGeoAssets = { topojson: geoAssets.topojson };

/**
 * `react-plotly.js`'s default export bundles the full `plotly.js` package.
 * We use the factory with `plotly.js-dist-min` (still every trace type we
 * need, including choropleth/geo -- just pre-minified) to avoid pulling in
 * two copies of Plotly.
 */
export const Plot = createPlotlyComponent(Plotly);
