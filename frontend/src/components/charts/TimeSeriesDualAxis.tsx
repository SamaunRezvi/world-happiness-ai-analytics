import { useEffect, useState } from "react";
import { fetchAggregate } from "../../api/client";
import { useAppContext } from "../../state/AppContext";
import { CATEGORICAL } from "../../theme/colors";
import { baseLayout, PLOT_CONFIG } from "../../theme/plotlyLayout";
import { ChartContainer } from "../ChartContainer";
import { Plot } from "../PlotlyChart";

const HAPPINESS_COLOR = CATEGORICAL[0]; // blue
const GDP_COLOR = CATEGORICAL[1]; // orange

/**
 * Time series / trend chart with a dual y-axis: Happiness Score (left)
 * vs. GDP per Capita (right) by year, for whatever the global filters
 * currently select. Dual-axis charts trade off some readability (the two
 * scales aren't directly comparable) -- mitigated here by matching each
 * axis's tick/label color to its line, so which axis belongs to which
 * series is unambiguous without cross-referencing the legend.
 */
export function TimeSeriesDualAxis() {
  const { filters } = useAppContext();
  const [rows, setRows] = useState<{ year: number; happiness: number | null; gdp: number | null }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchAggregate({
      groupBy: ["Year"],
      metrics: { "Happiness Score": "mean", "GDP per Capita": "mean" },
      filters,
      orderBy: "Year",
      descending: false,
    })
      .then((res) => {
        if (cancelled) return;
        setRows(
          res.records
            .map((r) => ({
              year: Number(r.Year),
              happiness: r["Happiness Score"] === null ? null : Number(r["Happiness Score"]),
              gdp: r["GDP per Capita"] === null ? null : Number(r["GDP per Capita"]),
            }))
            .sort((a, b) => a.year - b.year),
        );
      })
      .catch((err: Error) => !cancelled && setError(err.message))
      .finally(() => !cancelled && setLoading(false));

    return () => {
      cancelled = true;
    };
  }, [filters]);

  return (
    <ChartContainer
      title="Happiness Score vs. GDP per Capita Over Time"
      subtitle="GDP per Capita is logged GDP per capita (ln of real GDP, PPP-adjusted), not raw dollars."
      loading={loading}
      error={error}
    >
      {rows.length === 0 && !loading ? (
        <EmptyState />
      ) : (
        <Plot
          data={[
            {
              type: "scatter",
              mode: "lines+markers",
              name: "Happiness Score",
              x: rows.map((r) => r.year),
              y: rows.map((r) => r.happiness),
              line: { color: HAPPINESS_COLOR, width: 2 },
              marker: { color: HAPPINESS_COLOR, size: 8 },
              yaxis: "y",
              hovertemplate: "Year %{x}<br>Happiness Score: %{y:.3f}<extra></extra>",
            },
            {
              type: "scatter",
              mode: "lines+markers",
              name: "GDP per Capita",
              x: rows.map((r) => r.year),
              y: rows.map((r) => r.gdp),
              line: { color: GDP_COLOR, width: 2 },
              marker: { color: GDP_COLOR, size: 8 },
              yaxis: "y2",
              hovertemplate: "Year %{x}<br>GDP per Capita (index): %{y:.3f}<extra></extra>",
            },
          ]}
          layout={{
            ...baseLayout(),
            margin: { ...baseLayout().margin, r: 56, b: 80 },
            xaxis: { ...baseLayout().xaxis, title: { text: "Year" }, dtick: 1 },
            yaxis: {
              ...baseLayout().yaxis,
              title: { text: "Happiness Score", font: { color: HAPPINESS_COLOR }, standoff: 12 },
              tickfont: { color: HAPPINESS_COLOR },
            },
            // yaxis2 doesn't inherit baseLayout().yaxis (a second y-axis
            // can't reuse the primary axis's object as-is), so it was
            // missing the title `standoff` the primary axis gets -- with
            // none, Plotly places the rotated title right against its own
            // tick labels instead of clear of them, which is exactly what
            // was overlapping on narrow screens. automargin lets it claim
            // more room if the reserved margin still isn't enough.
            yaxis2: {
              title: { text: "GDP per Capita (index)", font: { color: GDP_COLOR }, standoff: 14 },
              tickfont: { color: GDP_COLOR },
              overlaying: "y",
              side: "right",
              showgrid: false,
              automargin: true,
            },
            legend: { ...baseLayout().legend, orientation: "h", x: 0, y: -0.28 },
          }}
          config={PLOT_CONFIG}
          style={{ width: "100%", height: "360px" }}
          useResizeHandler
        />
      )}
    </ChartContainer>
  );
}

function EmptyState() {
  return <div className="flex h-full items-center justify-center text-[15px] text-[var(--text-secondary)]">No data for the current filters.</div>;
}
