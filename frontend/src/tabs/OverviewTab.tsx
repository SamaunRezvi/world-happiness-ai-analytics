import { ChoroplethMap } from "../components/charts/ChoroplethMap";
import { CorrelationHeatmap } from "../components/charts/CorrelationHeatmap";
import { DistributionPlot } from "../components/charts/DistributionPlot";

/** Broad, dataset-level views: where, how spread out, and how the factors relate. */
export function OverviewTab() {
  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
      <div className="xl:col-span-2">
        <ChoroplethMap />
      </div>
      <DistributionPlot />
      <CorrelationHeatmap />
    </div>
  );
}
