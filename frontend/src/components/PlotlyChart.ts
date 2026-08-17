import Plotly from "plotly.js-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";

/**
 * `react-plotly.js`'s default export bundles the full `plotly.js` package.
 * We use the factory with `plotly.js-dist-min` (still every trace type we
 * need, including choropleth/geo -- just pre-minified) to avoid pulling in
 * two copies of Plotly.
 */
export const Plot = createPlotlyComponent(Plotly);
