import { useEffect, useMemo, useState } from "react";
import type { Data, PlotMouseEvent } from "plotly.js";
import { fetchAggregate } from "../../api/client";
import { useAppContext } from "../../state/AppContext";
import { CATEGORICAL } from "../../theme/colors";
import { baseLayout, PLOT_CONFIG } from "../../theme/plotlyLayout";
import { ChartContainer } from "../ChartContainer";
import { Plot } from "../PlotlyChart";

const EARLY_COLOR = CATEGORICAL[0]; // blue
const RECENT_COLOR = CATEGORICAL[1]; // orange
const DRILLDOWN_COLOR = CATEGORICAL[2]; // aqua

interface RegionRow {
  region: string;
  early: number | null;
  recent: number | null;
}

/**
 * Grouped bar: average Happiness Score by region, split into an "early"
 * and "recent" period (each clipped to the current global year filter,
 * so the year range slider still affects this chart). Click a region's
 * bars to drill into that region's countries (Task C2's drill-down
 * requirement); "Back to regions" returns to the top-level view.
 */
export function GroupedBarDrilldown() {
  const { meta, filters } = useAppContext();
  const [rows, setRows] = useState<RegionRow[]>([]);
  const [selectedRegion, setSelectedRegion] = useState<string | null>(null);
  const [drilldownRows, setDrilldownRows] = useState<{ country: string; happiness: number }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const periods = useMemo(() => {
    const midpoint = Math.floor((meta.year_min + meta.year_max) / 2);
    const earlyStart = Math.max(meta.year_min, filters.yearMin);
    const earlyEnd = Math.min(midpoint, filters.yearMax);
    const recentStart = Math.max(midpoint + 1, filters.yearMin);
    const recentEnd = Math.min(meta.year_max, filters.yearMax);
    const early = earlyStart <= earlyEnd ? { yearMin: earlyStart, yearMax: earlyEnd } : null;
    const recent = recentStart <= recentEnd ? { yearMin: recentStart, yearMax: recentEnd } : null;
    return {
      early,
      recent,
      // null (not a reversed-date string) when the filter narrows below the
      // early/recent midpoint split -- e.g. a single-year filter leaves only
      // one side valid; the other must be omitted, not mislabeled.
      label: {
        early: early ? `${earlyStart}-${earlyEnd}` : null,
        recent: recent ? `${recentStart}-${recentEnd}` : null,
      },
    };
  }, [meta.year_min, meta.year_max, filters.yearMin, filters.yearMax]);

  useEffect(() => {
    if (selectedRegion) return; // drill-down view fetches separately below
    let cancelled = false;
    setLoading(true);
    setError(null);

    const earlyPromise = periods.early
      ? fetchAggregate({
          groupBy: ["Region"],
          metrics: { "Happiness Score": "mean" },
          filters: { ...filters, yearMin: periods.early.yearMin, yearMax: periods.early.yearMax },
        })
      : Promise.resolve({ records: [], execution_time_ms: 0 });
    const recentPromise = periods.recent
      ? fetchAggregate({
          groupBy: ["Region"],
          metrics: { "Happiness Score": "mean" },
          filters: { ...filters, yearMin: periods.recent.yearMin, yearMax: periods.recent.yearMax },
        })
      : Promise.resolve({ records: [], execution_time_ms: 0 });

    Promise.all([earlyPromise, recentPromise])
      .then(([earlyRes, recentRes]) => {
        if (cancelled) return;
        const earlyMap = new Map(earlyRes.records.filter((r) => r.Region).map((r) => [String(r.Region), r["Happiness Score"] as number | null]));
        const recentMap = new Map(recentRes.records.filter((r) => r.Region).map((r) => [String(r.Region), r["Happiness Score"] as number | null]));
        const regions = new Set([...earlyMap.keys(), ...recentMap.keys()]);
        setRows(
          [...regions]
            .map((region) => ({ region, early: earlyMap.get(region) ?? null, recent: recentMap.get(region) ?? null }))
            .sort((a, b) => (b.recent ?? b.early ?? 0) - (a.recent ?? a.early ?? 0)),
        );
      })
      .catch((err: Error) => !cancelled && setError(err.message))
      .finally(() => !cancelled && setLoading(false));

    return () => {
      cancelled = true;
    };
  }, [filters, periods, selectedRegion]);

  useEffect(() => {
    if (!selectedRegion) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchAggregate({
      groupBy: ["Country"],
      metrics: { "Happiness Score": "mean" },
      filters,
      regionOverride: selectedRegion,
      orderBy: "happiness_score_mean",
      descending: true,
    })
      .then((res) => {
        if (cancelled) return;
        setDrilldownRows(
          res.records
            .filter((r) => r["Happiness Score"] !== null)
            .map((r) => ({ country: String(r.Country), happiness: Number(r["Happiness Score"]) })),
        );
      })
      .catch((err: Error) => !cancelled && setError(err.message))
      .finally(() => !cancelled && setLoading(false));

    return () => {
      cancelled = true;
    };
  }, [selectedRegion, filters]);

  const handleBarClick = (event: PlotMouseEvent) => {
    const region = event.points?.[0]?.x;
    if (typeof region === "string") setSelectedRegion(region);
  };

  return (
    <ChartContainer
      title={selectedRegion ? `${selectedRegion}: Happiness Score by Country` : "Happiness Score by Region: Early vs. Recent"}
      subtitle={
        selectedRegion
          ? "Click “Back to regions” to return."
          : [
              periods.label.early && `Early ${periods.label.early}`,
              periods.label.recent && `Recent ${periods.label.recent}`,
            ]
              .filter(Boolean)
              .join(" vs. ") + ". Click a region's bars to drill into its countries."
      }
      loading={loading}
      error={error}
    >
      {selectedRegion && (
        <button
          type="button"
          onClick={() => setSelectedRegion(null)}
          className="secondary-button mb-2 min-h-8 px-3 py-1 text-sm"
        >
          ← Back to regions
        </button>
      )}

      {!selectedRegion && rows.length > 0 && (
        <Plot
          data={
            [
              periods.label.early && {
                type: "bar",
                name: `Early (${periods.label.early})`,
                x: rows.map((r) => r.region),
                y: rows.map((r) => r.early),
                marker: { color: EARLY_COLOR },
                hovertemplate: "%{x}<br>Early avg: %{y:.3f}<extra></extra>",
              },
              periods.label.recent && {
                type: "bar",
                name: `Recent (${periods.label.recent})`,
                x: rows.map((r) => r.region),
                y: rows.map((r) => r.recent),
                marker: { color: RECENT_COLOR },
                hovertemplate: "%{x}<br>Recent avg: %{y:.3f}<extra></extra>",
              },
            ].filter(Boolean) as Data[]
          }
          layout={{
            ...baseLayout(),
            // Legend sits above the plot (not pinned at a fixed fraction
            // below it) -- a legend anchored below the axis at a raw y
            // offset collides with the rotated region labels once those
            // labels grow taller than whatever offset was tuned for, since
            // automargin only reserves room for the axis itself, not for
            // an unrelated legend sitting in that same margin.
            margin: { l: 60, r: 20, t: 56, b: 110 },
            barmode: "group",
            xaxis: { ...baseLayout().xaxis, tickangle: -35, automargin: true },
            yaxis: { ...baseLayout().yaxis, title: { text: "Mean Happiness Score" } },
            legend: { ...baseLayout().legend, orientation: "h", x: 0, y: 1.16, yanchor: "bottom" },
          }}
          config={PLOT_CONFIG}
          style={{ width: "100%", height: "340px" }}
          useResizeHandler
          onClick={handleBarClick}
        />
      )}

      {selectedRegion && drilldownRows.length > 0 && (
        <Plot
          data={[
            {
              type: "bar",
              x: drilldownRows.map((r) => r.country),
              y: drilldownRows.map((r) => r.happiness),
              marker: { color: DRILLDOWN_COLOR },
              hovertemplate: "%{x}<br>Happiness Score: %{y:.3f}<extra></extra>",
            },
          ]}
          layout={{
            ...baseLayout(),
            margin: { l: 60, r: 20, t: 10, b: 130 },
            xaxis: { ...baseLayout().xaxis, tickangle: -45, automargin: true },
            yaxis: { ...baseLayout().yaxis, title: { text: "Mean Happiness Score" } },
            showlegend: false,
          }}
          config={PLOT_CONFIG}
          style={{ width: "100%", height: "300px" }}
          useResizeHandler
        />
      )}
    </ChartContainer>
  );
}
