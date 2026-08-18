import { ChoroplethMap } from "../components/charts/ChoroplethMap";
import { CorrelationHeatmap } from "../components/charts/CorrelationHeatmap";
import { DistributionPlot } from "../components/charts/DistributionPlot";
import { OverviewStats } from "../components/OverviewStats";
import { useAppContext } from "../state/AppContext";

/** Broad, dataset-level views: where, how spread out, and how the factors relate. */
export function OverviewTab() {
  const { meta, filters } = useAppContext();

  const filterSummary =
    filters.regions.length > 0
      ? filters.regions.length === 1
        ? filters.regions[0]
        : `${filters.regions.length} regions`
      : filters.countries.length > 0
        ? filters.countries.length === 1
          ? filters.countries[0]
          : `${filters.countries.length} countries`
        : "the full dataset";

  return (
    <div>
      <div className="page-head">
        <p className="page-eyebrow">Overview</p>
        <h1 className="page-title">
          Global wellbeing, {meta.year_min}–{meta.year_max}
        </h1>
        <p className="page-sub">
          Filtered to {filterSummary}. Adjust the filters on the left to update every chart on this page.
        </p>
      </div>

      <OverviewStats />

      <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="xl:col-span-2">
          <ChoroplethMap />
        </div>
        <DistributionPlot />
        <CorrelationHeatmap />
      </div>
    </div>
  );
}
