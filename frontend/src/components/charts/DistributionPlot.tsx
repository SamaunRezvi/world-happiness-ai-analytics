import { useEffect, useState } from "react";
import { fetchAggregate } from "../../api/client";
import { useAppContext } from "../../state/AppContext";
import { CATEGORICAL } from "../../theme/colors";
import { baseLayout, PLOT_CONFIG } from "../../theme/plotlyLayout";
import { ChartContainer } from "../ChartContainer";
import { Plot } from "../PlotlyChart";

const BOX_COLOR = CATEGORICAL[0]; // blue

/**
 * Distribution of Happiness Score by region (box plot). Each region gets
 * the same single hue -- identity is carried by the x-axis position and
 * label, not by color, since the dataset has 10 regions and the
 * validated categorical palette only clears its CVD/contrast checks up to
 * 8 (see dataviz skill, palette.md) -- a 9th/10th distinct hue would be
 * an unvalidated color, not a documented one.
 */
export function DistributionPlot() {
  const { filters } = useAppContext();
  const [byRegion, setByRegion] = useState<Record<string, number[]>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    // Group by the natural key (Country, Year, Region) so each group is
    // already a single row -- "mean" is a passthrough that gets us
    // row-level Happiness Score values per region for the box plot.
    fetchAggregate({
      groupBy: ["Country", "Year", "Region"],
      metrics: { "Happiness Score": "mean" },
      filters,
    })
      .then((res) => {
        if (cancelled) return;
        const grouped: Record<string, number[]> = {};
        for (const r of res.records) {
          const region = r.Region;
          const value = r["Happiness Score"];
          if (region === null || value === null) continue;
          const key = String(region);
          (grouped[key] ??= []).push(Number(value));
        }
        setByRegion(grouped);
      })
      .catch((err: Error) => !cancelled && setError(err.message))
      .finally(() => !cancelled && setLoading(false));

    return () => {
      cancelled = true;
    };
  }, [filters]);

  const regions = Object.keys(byRegion).sort(
    (a, b) => median(byRegion[b]) - median(byRegion[a]), // happiest region first
  );

  return (
    <ChartContainer title="Happiness Score Distribution by Region" loading={loading} error={error}>
      {regions.length === 0 && !loading ? (
        <div className="flex h-full items-center justify-center text-[15px] text-[var(--text-secondary)]">No data for the current filters.</div>
      ) : (
        <Plot
          data={regions.map((region) => ({
            type: "box",
            name: region,
            y: byRegion[region],
            marker: { color: BOX_COLOR },
            line: { color: BOX_COLOR, width: 1.5 },
            fillcolor: `${BOX_COLOR}1a`, // ~10% opacity fill, per mark spec
            boxpoints: "outliers",
            hovertemplate: `${region}<br>Happiness Score: %{y:.3f}<extra></extra>`,
          }))}
          layout={{
            ...baseLayout(),
            margin: { l: 60, r: 20, t: 20, b: 130 },
            xaxis: { ...baseLayout().xaxis, tickangle: -35, automargin: true },
            yaxis: { ...baseLayout().yaxis, title: { text: "Happiness Score" } },
            showlegend: false,
          }}
          config={PLOT_CONFIG}
          style={{ width: "100%", height: "380px" }}
          useResizeHandler
        />
      )}
    </ChartContainer>
  );
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 !== 0 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}
