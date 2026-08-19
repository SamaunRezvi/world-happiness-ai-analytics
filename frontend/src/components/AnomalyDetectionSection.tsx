import { useMemo, useState } from "react";
import type { Data } from "plotly.js";
import { fetchAnomalyScan } from "../api/client";
import type { AnomalyResponse } from "../api/types";
import { useAppContext } from "../state/AppContext";
import { CHROME, STATUS } from "../theme/colors";
import { baseLayout, PLOT_CONFIG } from "../theme/plotlyLayout";
import { Plot } from "./PlotlyChart";

// Plotly's marker.color doesn't resolve CSS var() strings (silently falls
// back to its own default colorway instead) -- confirmed by inspecting the
// rendered SVG fill, so this needs a literal hex, unlike axis/grid colors
// (a different Plotly code path) which do resolve var() correctly.
const NORMAL_COLOR = "#8E8E93";
const OUTLIER_COLOR = STATUS.critical;

/** Deterministic per-point x-jitter so same-year points fan out instead of stacking on one vertical line. */
function buildJitteredX(points: { year: number }[]): number[] {
  const countByYear = new Map<number, number>();
  const seenByYear = new Map<number, number>();
  for (const p of points) countByYear.set(p.year, (countByYear.get(p.year) ?? 0) + 1);

  return points.map((p) => {
    const total = countByYear.get(p.year) ?? 1;
    const seen = seenByYear.get(p.year) ?? 0;
    seenByYear.set(p.year, seen + 1);
    const spread = Math.min(0.35, total / 40);
    const offset = total > 1 ? (seen / (total - 1) - 0.5) * 2 * spread : 0;
    return p.year + offset;
  });
}

function buildScatter(response: AnomalyResponse): Data[] {
  const normal = response.points.filter((p) => !p.is_outlier);
  const outliers = response.points.filter((p) => p.is_outlier);

  return [
    {
      type: "scatter",
      mode: "markers",
      name: "Normal",
      x: buildJitteredX(normal),
      y: normal.map((p) => p.value),
      text: normal.map((p) => `${p.country} (${p.year})`),
      marker: { color: NORMAL_COLOR, size: 6, opacity: 0.5 },
      hovertemplate: `%{text}<br>%{y}<extra></extra>`,
    },
    {
      type: "scatter",
      mode: "markers",
      name: "Flagged outlier",
      x: buildJitteredX(outliers),
      y: outliers.map((p) => p.value),
      text: outliers.map((p) => `${p.country} (${p.year})`),
      marker: { color: OUTLIER_COLOR, size: 10, symbol: "diamond", line: { color: "#fff", width: 1 } },
      hovertemplate: `%{text}<br>%{y}<extra></extra>`,
    },
  ];
}

/**
 * Task D2: Anomaly Detection. Builds on the existing IQR machinery
 * (`data.quality.iqr_bounds`/`get_outlier_rows`, already used by Task
 * B3's static Anomaly/Outlier Report) but makes it interactive: the user
 * picks which metric to scan, flagged points are styled differently on a
 * real scatter of every row (not just listed in a table), and the most
 * extreme flagged rows get a real LLM-generated explanation each
 * (`llm.anomaly.detect_anomalies`, via the same `generate_narrative`
 * helper `llm.insights` already uses) -- never a hardcoded/templated
 * explanation.
 */
export function AnomalyDetectionSection() {
  const { meta } = useAppContext();
  const [column, setColumn] = useState<string>(meta.metrics[0] ?? "Happiness Score");
  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState<AnomalyResponse | null>(null);
  const [requestError, setRequestError] = useState<string | null>(null);

  async function handleScan() {
    setLoading(true);
    setRequestError(null);
    try {
      const res = await fetchAnomalyScan(column);
      setResponse(res);
    } catch (err) {
      setRequestError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  const scatterData = useMemo(() => (response ? buildScatter(response) : []), [response]);

  return (
    <section className="analysis-card surface-card p-5 sm:p-6">
      <p className="eyebrow mb-1.5">Statistical scan</p>
      <h2 className="mb-1 text-lg font-semibold tracking-[-0.025em]" style={{ color: CHROME.textPrimary }}>
        Anomaly Detection
      </h2>
      <p className="mb-5 max-w-3xl text-justify text-[13.5px] leading-[1.55] [text-justify:inter-word]" style={{ color: CHROME.textSecondary }}>
        Scan a metric for IQR outliers (Tukey's fences). Flagged points are highlighted on the chart below; the most
        extreme rows include a contextual explanation.
      </p>

      <div className="flex flex-wrap items-center gap-3">
        <select
          value={column}
          onChange={(e) => setColumn(e.target.value)}
          className="control min-w-52 px-3 py-1.5 text-[15px]"
        >
          {meta.metrics.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={handleScan}
          disabled={loading}
          className="primary-button px-5 py-2"
        >
          {loading ? "Scanning…" : "Scan for anomalies"}
        </button>
      </div>

      {requestError && (
        <p className="mt-4 rounded-xl bg-red-50/70 px-4 py-3 text-[15px]" style={{ color: STATUS.critical }}>
          {requestError}
        </p>
      )}

      {response && (
        <div className="mt-6 border-t border-black/[0.07] pt-5">
          <p className="mb-2 text-sm" style={{ color: CHROME.textSecondary }}>
            {response.total_outliers} of {response.points.length} country-year observations flagged (outside [
            {response.lower_bound}, {response.upper_bound}]).
          </p>
          <Plot
            data={scatterData}
            layout={{
              ...baseLayout(),
              margin: { ...baseLayout().margin, b: 80 },
              xaxis: { ...baseLayout().xaxis, title: { text: "Year" }, tickmode: "linear" },
              yaxis: { ...baseLayout().yaxis, title: { text: response.column } },
              legend: { ...baseLayout().legend, orientation: "h", x: 0, y: -0.28 },
            }}
            config={PLOT_CONFIG}
            style={{ width: "100%", height: "360px" }}
            useResizeHandler
          />

          {response.flagged.length > 0 && (
            <div className="mt-4 flex flex-col gap-2.5">
              <h3 className="text-[12.5px] font-semibold uppercase tracking-wide" style={{ color: CHROME.textSecondary }}>
                Most extreme flagged rows ({response.flagged.length} of {response.total_outliers} explained)
              </h3>
              {response.flagged.map((f) => (
                <div key={`${f.country}-${f.year}`} className="flagged-row text-[15px]">
                  <div className="min-w-0">
                    <p style={{ color: CHROME.textPrimary }}>
                      <span className="font-semibold">
                        {f.country} · {f.year}
                      </span>
                      {f.region && <span style={{ color: CHROME.textSecondary }}> · {f.region}</span>}
                    </p>
                    <p className="mt-0.5 text-sm" style={{ color: CHROME.textSecondary }}>
                      {response.column} {f.value} ({f.deviation_from_median >= 0 ? "+" : ""}
                      {f.deviation_from_median} vs. median)
                      {f.explanation ? ` · ${f.explanation}` : ""}
                    </p>
                  </div>
                  <span className="status-dot critical shrink-0" aria-hidden="true" />
                </div>
              ))}
              {response.explanation_error && (
                <p className="text-sm italic" style={{ color: CHROME.textSecondary }}>
                  Explanation generation issue: {response.explanation_error}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
