import { useEffect, useState } from "react";
import type { Data } from "plotly.js";
import type { AggregateRecord, AiChartData, AiChartType } from "../api/types";
import { CATEGORICAL, CHROME } from "../theme/colors";
import { baseLayout, PLOT_CONFIG } from "../theme/plotlyLayout";
import { Plot } from "./PlotlyChart";

interface AiResultChartProps {
  chart: AiChartData;
  /** Reports the live Plotly DOM node so the parent can snapshot it for export (Task C4). */
  onGraphDiv?: (graphDiv: HTMLElement | null) => void;
}

const CHART_TYPE_OPTIONS: { value: AiChartType; label: string }[] = [
  { value: "bar", label: "Bar" },
  { value: "line", label: "Line" },
  { value: "scatter", label: "Scatter" },
  { value: "table", label: "Table" },
];

function isNumericColumn(records: AggregateRecord[], column: string): boolean {
  return records.some((r) => typeof r[column] === "number");
}

function buildTraces(
  type: "bar" | "line" | "scatter",
  records: AggregateRecord[],
  xCol: string,
  yCol: string,
  seriesCol: string | null,
): Data[] {
  if (type === "bar") {
    return [
      {
        type: "bar",
        x: records.map((r) => r[xCol]),
        y: records.map((r) => r[yCol]),
        marker: { color: CATEGORICAL[0] },
        hovertemplate: `%{x}<br>${yCol}: %{y:.3f}<extra></extra>`,
      },
    ];
  }

  if (type === "scatter") {
    return [
      {
        type: "scatter",
        mode: "markers",
        x: records.map((r) => r[xCol]),
        y: records.map((r) => r[yCol]),
        marker: { color: CATEGORICAL[0], size: 7, opacity: 0.75 },
        hovertemplate: `${xCol}: %{x}<br>${yCol}: %{y}<extra></extra>`,
      },
    ];
  }

  // line
  if (!seriesCol) {
    const sorted = [...records].sort((a, b) => Number(a[xCol]) - Number(b[xCol]));
    return [
      {
        type: "scatter",
        mode: "lines+markers",
        x: sorted.map((r) => r[xCol]),
        y: sorted.map((r) => r[yCol]),
        line: { color: CATEGORICAL[0], width: 2 },
        marker: { color: CATEGORICAL[0] },
        hovertemplate: `${xCol} %{x}<br>${yCol}: %{y:.3f}<extra></extra>`,
      },
    ];
  }

  const groups = new Map<string, AggregateRecord[]>();
  for (const r of records) {
    const key = String(r[seriesCol]);
    const bucket = groups.get(key);
    if (bucket) bucket.push(r);
    else groups.set(key, [r]);
  }
  return [...groups.entries()].map(([key, rows], i) => {
    const sorted = [...rows].sort((a, b) => Number(a[xCol]) - Number(b[xCol]));
    return {
      type: "scatter",
      mode: "lines+markers",
      name: key,
      x: sorted.map((r) => r[xCol]),
      y: sorted.map((r) => r[yCol]),
      line: { color: CATEGORICAL[i % CATEGORICAL.length], width: 2 },
      marker: { color: CATEGORICAL[i % CATEGORICAL.length] },
      hovertemplate: `${key}<br>${xCol} %{x}<br>${yCol}: %{y:.3f}<extra></extra>`,
    };
  });
}

/**
 * Renders the AI Assistant's auto-selected chart type (Task C3) with a
 * dropdown letting the user override it. Overriding is purely client-side
 * (the same records/columns already fetched are just displayed
 * differently) -- no re-query needed.
 */
export function AiResultChart({ chart, onGraphDiv }: AiResultChartProps) {
  const [overrideType, setOverrideType] = useState<AiChartType>(
    chart.chart_type === "none" ? "table" : chart.chart_type,
  );

  useEffect(() => {
    setOverrideType(chart.chart_type === "none" ? "table" : chart.chart_type);
  }, [chart]);

  const columns = chart.columns;
  const records = chart.records;
  const numericColumns = columns.filter((c) => isNumericColumn(records, c));
  const categoricalColumns = columns.filter((c) => !numericColumns.includes(c));
  const yearColumn = columns.find((c) => c.trim().toLowerCase() === "year") ?? null;

  let xCol = chart.x_column ?? categoricalColumns[0] ?? columns[0];
  let yCol = chart.y_column ?? numericColumns[0] ?? columns[1];

  if (overrideType === "bar") {
    xCol = categoricalColumns.includes(xCol) ? xCol : (categoricalColumns[0] ?? xCol);
    yCol = numericColumns.includes(yCol) ? yCol : (numericColumns[0] ?? yCol);
  } else if (overrideType === "line") {
    xCol = yearColumn ?? xCol;
    yCol = numericColumns.find((c) => c !== xCol) ?? numericColumns[0] ?? yCol;
  } else if (overrideType === "scatter" && numericColumns.length >= 2) {
    xCol = numericColumns[0];
    yCol = numericColumns[1];
  }

  const canRenderChart =
    (overrideType === "bar" && categoricalColumns.length >= 1 && numericColumns.length >= 1) ||
    (overrideType === "line" && numericColumns.length >= 1) ||
    (overrideType === "scatter" && numericColumns.length >= 2);

  const seriesColumn = chart.series_column && categoricalColumns.includes(chart.series_column) ? chart.series_column : null;

  return (
    <div>
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="text-xs italic" style={{ color: CHROME.textMuted }}>
          {chart.caption ?? (chart.caption_error ? "" : "")}
        </p>
        <div className="flex shrink-0 items-center gap-1.5">
          <label className="text-xs" style={{ color: CHROME.textMuted }}>
            Chart type
          </label>
          <select
            value={overrideType}
            onChange={(e) => setOverrideType(e.target.value as AiChartType)}
            className="rounded border px-1.5 py-1 text-xs"
            style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
          >
            {CHART_TYPE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {overrideType === "table" || !canRenderChart ? (
        <div className="overflow-x-auto">
          {!canRenderChart && overrideType !== "table" && (
            <p className="mb-2 text-xs" style={{ color: CHROME.textMuted }}>
              Not enough {overrideType === "scatter" ? "numeric columns" : "suitable columns"} for a {overrideType} chart
              — showing a table instead.
            </p>
          )}
          <table className="w-full text-left text-xs">
            <thead>
              <tr>
                {columns.map((c) => (
                  <th
                    key={c}
                    className="border-b px-2 py-1 font-semibold"
                    style={{ borderColor: CHROME.border, color: CHROME.textPrimary }}
                  >
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {records.map((row, i) => (
                // eslint-disable-next-line react/no-array-index-key
                <tr key={i}>
                  {columns.map((c) => (
                    <td
                      key={c}
                      className="border-b px-2 py-1"
                      style={{ borderColor: CHROME.border, color: CHROME.textSecondary }}
                    >
                      {row[c] === null || row[c] === undefined ? "—" : String(row[c])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Plot
          data={buildTraces(overrideType, records, xCol, yCol, overrideType === "line" ? seriesColumn : null)}
          layout={{
            ...baseLayout(),
            xaxis: { ...baseLayout().xaxis, title: { text: xCol }, tickangle: overrideType === "bar" ? -35 : 0, automargin: true },
            yaxis: { ...baseLayout().yaxis, title: { text: yCol } },
            showlegend: overrideType === "line" && !!seriesColumn,
            legend: { ...baseLayout().legend, orientation: "h", y: -0.3 },
          }}
          config={PLOT_CONFIG}
          style={{ width: "100%", height: "360px" }}
          useResizeHandler
          onInitialized={(_figure, graphDiv) => onGraphDiv?.(graphDiv as unknown as HTMLElement)}
          onUpdate={(_figure, graphDiv) => onGraphDiv?.(graphDiv as unknown as HTMLElement)}
        />
      )}
    </div>
  );
}
