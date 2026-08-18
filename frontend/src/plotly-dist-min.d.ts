declare module "plotly.js-dist-min" {
  import * as Plotly from "plotly.js";
  export = Plotly;
}

declare module "plotly.js/dist/plotly-geo-assets.js" {
  const geoAssets: {
    topojson: Record<string, unknown>;
    version: string;
  };
  export default geoAssets;
}
