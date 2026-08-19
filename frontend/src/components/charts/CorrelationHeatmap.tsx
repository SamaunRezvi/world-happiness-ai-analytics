import { useEffect, useRef, useState } from "react";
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
  const scrollRef = useRef<HTMLDivElement>(null);
  const [scrollEdge, setScrollEdge] = useState({ start: true, end: true });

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

  // Fade the card edge only on the side that actually has more content to
  // scroll to -- a quiet, native-feeling "there's more" hint instead of a
  // bare browser scrollbar, which is what a 7x7 matrix needs on a phone.
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const update = () => {
      setScrollEdge({
        start: el.scrollLeft <= 1,
        end: el.scrollLeft >= el.scrollWidth - el.clientWidth - 1,
      });
    };
    update();
    el.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    return () => {
      el.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, [matrix]);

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
          wrapper scroll instead. The floor (in CSS, gated to <=680px) only
          kicks in where the card is genuinely too narrow for it -- at
          tablet/laptop/desktop widths the card already has more room than
          that floor, so forcing it there would have clipped the chart's
          right edge instead of helping (verified: at 1280-1440px, this
          card's own content width is ~470-520px, narrower than a naive
          fixed 540px floor would have allowed for). */}
      <div
        ref={scrollRef}
        className={`chart-scroll ${!scrollEdge.start ? "fade-start" : ""} ${!scrollEdge.end ? "fade-end" : ""}`}
      >
        <div className="heatmap-plot-wrap">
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
                  size: 13,
                },
                hovertemplate: "%{y} vs %{x}<br>r = %{z:.3f}<extra></extra>",
              },
            ]}
            layout={{
              ...baseLayout(),
              margin: { l: 155, r: 40, t: 20, b: 115 },
              xaxis: { ...baseLayout().xaxis, tickangle: -40, automargin: true },
              yaxis: { ...baseLayout().yaxis, autorange: "reversed", automargin: true },
            }}
            config={PLOT_CONFIG}
            style={{ width: "100%", height: "400px" }}
            useResizeHandler
          />
        </div>
      </div>
    </ChartContainer>
  );
}
