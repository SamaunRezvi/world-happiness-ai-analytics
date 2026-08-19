import { useEffect, useState } from "react";
import { fetchRegression } from "../../api/client";
import { useAppContext } from "../../state/AppContext";
import type { RegressionResponse } from "../../api/types";
import { CATEGORICAL, STATUS } from "../../theme/colors";
import { baseLayout, PLOT_CONFIG } from "../../theme/plotlyLayout";
import { ChartContainer } from "../ChartContainer";
import { Plot } from "../PlotlyChart";

const POINT_COLOR = CATEGORICAL[0]; // accent blue
// Reference's own "GDP vs happiness" example draws the fit line in red,
// dashed -- matched here exactly rather than reusing a second categorical hue.
const LINE_COLOR = STATUS.critical;

const X_COLUMN = "GDP per Capita";
const Y_COLUMN = "Happiness Score";

/** Scatter plot with OLS regression line + 95% confidence band (Task C2). */
export function ScatterRegression() {
  const { filters } = useAppContext();
  const [data, setData] = useState<RegressionResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchRegression(X_COLUMN, Y_COLUMN, filters)
      .then((res) => !cancelled && setData(res))
      .catch((err: Error) => !cancelled && setError(err.message))
      .finally(() => !cancelled && setLoading(false));

    return () => {
      cancelled = true;
    };
  }, [filters]);

  return (
    <ChartContainer
      title={`${X_COLUMN} vs. ${Y_COLUMN}`}
      subtitle={
        data
          ? `n=${data.n} · R²=${data.r_squared.toFixed(3)} · GDP per Capita is logged GDP per capita, not raw dollars.`
          : "GDP per Capita is logged GDP per capita (ln of real GDP), not raw dollars."
      }
      loading={loading}
      error={error}
    >
      {data && (
        <Plot
          data={[
            {
              type: "scatter",
              mode: "markers",
              name: "Countries (by year)",
              x: data.points.map((p) => p.x),
              y: data.points.map((p) => p.y),
              marker: { color: POINT_COLOR, size: 6, opacity: 0.55 },
              hovertemplate: `${X_COLUMN}: %{x:.3f}<br>${Y_COLUMN}: %{y:.3f}<extra></extra>`,
            },
            {
              type: "scatter",
              mode: "lines",
              name: "95% confidence band",
              x: [...data.line.map((p) => p.x), ...[...data.line].reverse().map((p) => p.x)],
              y: [...data.line.map((p) => p.y_upper), ...[...data.line].reverse().map((p) => p.y_lower)],
              fill: "toself",
              fillcolor: `${LINE_COLOR}1a`,
              line: { color: "transparent" },
              hoverinfo: "skip",
              showlegend: true,
            },
            {
              type: "scatter",
              mode: "lines",
              name: "Regression line",
              x: data.line.map((p) => p.x),
              y: data.line.map((p) => p.y),
              line: { color: LINE_COLOR, width: 1.5, dash: "dash" },
              hovertemplate: `${X_COLUMN}: %{x:.2f}<br>Predicted ${Y_COLUMN}: %{y:.3f}<extra></extra>`,
            },
          ]}
          layout={{
            ...baseLayout(),
            // The default shared bottom margin is sized for an axis with
            // no title; this chart stacks an x-axis title AND a 3-item
            // legend below the plot, so it needs real room of its own --
            // a legend at a raw y offset with too little margin collides
            // with the axis title sitting in that same space.
            margin: { ...baseLayout().margin, b: 95 },
            xaxis: { ...baseLayout().xaxis, title: { text: `${X_COLUMN} (log scale)` } },
            yaxis: { ...baseLayout().yaxis, title: { text: Y_COLUMN } },
            legend: { ...baseLayout().legend, orientation: "h", x: 0, y: -0.34 },
          }}
          config={PLOT_CONFIG}
          style={{ width: "100%", height: "380px" }}
          useResizeHandler
        />
      )}
    </ChartContainer>
  );
}
