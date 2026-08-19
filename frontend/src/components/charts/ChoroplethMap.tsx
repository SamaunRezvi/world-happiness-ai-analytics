import { useEffect, useState } from "react";
import { fetchAggregate } from "../../api/client";
import { useAppContext } from "../../state/AppContext";
import { SEQUENTIAL_BLUE } from "../../theme/colors";
import { baseLayout, PLOT_CONFIG } from "../../theme/plotlyLayout";
import { ChartContainer } from "../ChartContainer";
import { Plot } from "../PlotlyChart";

const COLORSCALE: [number, string][] = SEQUENTIAL_BLUE.map((hex, i) => [i / (SEQUENTIAL_BLUE.length - 1), hex]);

/**
 * Geographic choropleth: average Happiness Score per country, over
 * whatever years/regions/countries the global filters currently select.
 *
 * Known limitation: Plotly's built-in `locationmode: "country names"`
 * geometry doesn't include every entry in this dataset's Country column
 * (a few disputed-territory names -- e.g. North Cyprus, Palestinian
 * Territories, Somaliland, Kosovo -- have no matching shape and render
 * blank). A full ISO-3166 country-code mapping would fix this but is out
 * of scope for this pass.
 */
export function ChoroplethMap() {
  const { filters } = useAppContext();
  const [rows, setRows] = useState<{ country: string; happiness: number }[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchAggregate({
      groupBy: ["Country"],
      metrics: { "Happiness Score": "mean" },
      filters,
    })
      .then((res) => {
        if (cancelled) return;
        setRows(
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
  }, [filters]);

  return (
    <ChartContainer
      title="Average Happiness Score by Country"
      subtitle="A few disputed-territory names may render blank (no matching map shape)."
      loading={loading}
      error={error}
    >
      {rows.length === 0 && !loading ? (
        <div className="flex h-full items-center justify-center text-[15px] text-[var(--text-secondary)]">No data for the current filters.</div>
      ) : (
        <Plot
          data={[
            {
              type: "choropleth",
              locationmode: "country names",
              locations: rows.map((r) => r.country),
              z: rows.map((r) => r.happiness),
              text: rows.map((r) => r.country),
              colorscale: COLORSCALE,
              zmin: 1,
              zmax: 8,
              colorbar: { title: { text: "Happiness\nScore" } },
              hovertemplate: "%{text}<br>Happiness Score: %{z:.3f}<extra></extra>",
              // Literal hex, not a CSS var() string -- Plotly's marker.line.color
              // doesn't resolve var() (confirmed by inspecting the rendered SVG,
              // which fell back to Plotly's own default gray instead), unlike
              // axis/grid colors which use a different, var()-aware code path.
              marker: { line: { color: "#FFFFFF", width: 0.55 } },
            },
          ]}
          layout={{
            ...baseLayout(),
            geo: {
              showframe: false,
              showcoastlines: false,
              showland: true,
              projection: { type: "natural earth" },
              bgcolor: "rgba(0,0,0,0)",
              landcolor: "#ECEEF1",
              oceancolor: "rgba(0,113,227,0.06)",
              showocean: true,
              // Plotly's default natural-earth fit preserves the whole
              // globe's aspect ratio and centers it, which leaves a lot of
              // dead space on a wide-but-short card. fitbounds crops the
              // frame to the actual plotted countries instead (no
              // Antarctica, no empty polar ocean), so the map itself fills
              // far more of the box -- still fully auto-fit, never clipped.
              fitbounds: "locations",
            },
            margin: { l: 0, r: 0, t: 10, b: 10 },
          }}
          config={PLOT_CONFIG}
          style={{ width: "100%", height: "440px" }}
          useResizeHandler
        />
      )}
    </ChartContainer>
  );
}
