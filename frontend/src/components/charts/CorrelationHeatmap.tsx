import { useEffect, useState } from "react";
import { fetchCorrelation } from "../../api/client";
import { useAppContext } from "../../state/AppContext";
import { chartChrome, DIVERGING } from "../../theme/colors";
import { baseLayout, PLOT_CONFIG } from "../../theme/plotlyLayout";
import { ChartContainer } from "../ChartContainer";
import { Plot } from "../PlotlyChart";

// Positive = accent blue, negative = red, matching the reference's own
// correlation-matrix example exactly (1.0/.79/.51 blue-shaded, -.73/-.21 red-shaded).
const COLORSCALE: [number, string][] = [
  [0, DIVERGING.negative],
  [0.5, DIVERGING.neutral],
  [1, DIVERGING.positive],
];

/** Correlation heatmap across the numeric wellbeing factors (Task C2). */
export function CorrelationHeatmap() {
  const { filters } = useAppContext();
  const [columns, setColumns] = useState<string[]>([]);
  const [matrix, setMatrix] = useState<number[][]>([]);
  const [n, setN] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchCorrelation(filters)
      .then((res) => {
        if (cancelled) return;
        setColumns(res.columns);
        setMatrix(res.matrix);
        setN(res.n);
      })
      .catch((err: Error) => !cancelled && setError(err.message))
      .finally(() => !cancelled && setLoading(false));

    return () => {
      cancelled = true;
    };
  }, [filters]);

  return (
    <ChartContainer
      title="Correlation Between Wellbeing Factors"
      subtitle={`Pearson correlation across ${n.toLocaleString()} country-year observations in the current filter.`}
      loading={loading}
      error={error}
    >
      {/* A 7x7 labeled matrix needs real horizontal room to stay legible --
          rather than let Plotly's resize handler squash it to illegibility
          on a narrow phone, give it a readable floor width and let this
          wrapper scroll instead. */}
      <div className="overflow-x-auto">
        <div style={{ minWidth: "540px" }}>
          <Plot
            data={[
              {
                type: "heatmap",
                x: columns,
                y: columns,
                z: matrix,
                zmin: -1,
                zmax: 1,
                colorscale: COLORSCALE,
                colorbar: { title: { text: "r" } },
                text: matrix.map((row) => row.map((v) => v.toFixed(2))),
                texttemplate: "%{text}",
                // White text on saturated cells, dark text on near-neutral ones --
                // matches the reference's own heatmap example (its .31/-.21 cells
                // get the dark-text exception, everything more saturated stays
                // white). Literal per-theme hex via chartChrome(), not CHROME's
                // var() strings -- Plotly can't resolve those (see theme/colors.ts).
                textfont: {
                  color: matrix.map((row) => row.map((v) => (Math.abs(v) < 0.4 ? chartChrome().textPrimary : "#ffffff"))),
                  size: 10,
                },
                hovertemplate: "%{y} vs %{x}<br>r = %{z:.3f}<extra></extra>",
              },
            ]}
            layout={{
              ...baseLayout(),
              margin: { l: 140, r: 40, t: 20, b: 100 },
              xaxis: { ...baseLayout().xaxis, tickangle: -40, automargin: true },
              yaxis: { ...baseLayout().yaxis, autorange: "reversed" },
            }}
            config={PLOT_CONFIG}
            style={{ width: "100%", height: "380px" }}
            useResizeHandler
          />
        </div>
      </div>
    </ChartContainer>
  );
}
