import { GroupedBarDrilldown } from "../components/charts/GroupedBarDrilldown";
import { ScatterRegression } from "../components/charts/ScatterRegression";
import { TimeSeriesDualAxis } from "../components/charts/TimeSeriesDualAxis";

/** Interactive/comparative views: trends over time, relationships, and region drill-down. */
export function ExplorationTab() {
  return (
    <div>
      <div className="page-head">
        <p className="page-eyebrow">Exploration</p>
        <h1 className="page-title">Explore the dataset</h1>
        <p className="page-sub">Drill into any region or country. Click a bar to filter; use Back to return.</p>
      </div>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <TimeSeriesDualAxis />
        <ScatterRegression />
        <div className="xl:col-span-2">
          <GroupedBarDrilldown />
        </div>
      </div>
    </div>
  );
}
