import { useMemo, useState } from "react";
import type { Data } from "plotly.js";
import { postComparativeAnalysis } from "../api/client";
import type { ComparativeResponse, GroupSpecInput } from "../api/types";
import { useAppContext } from "../state/AppContext";
import { CATEGORICAL, CHROME, STATUS } from "../theme/colors";
import { baseLayout, PLOT_CONFIG } from "../theme/plotlyLayout";
import { MarkdownView } from "./MarkdownView";
import { Plot } from "./PlotlyChart";

const GROUP_A_COLOR = CATEGORICAL[0]; // blue
const GROUP_B_COLOR = CATEGORICAL[1]; // orange

interface GroupFormState {
  label: string;
  region: string; // "" = all regions
  yearMin: number;
  yearMax: number;
}

function GroupEditor({
  title,
  color,
  value,
  onChange,
  regions,
  yearOptions,
}: {
  title: string;
  color: string;
  value: GroupFormState;
  onChange: (next: GroupFormState) => void;
  regions: string[];
  yearOptions: number[];
}) {
  return (
    <div className="flex-1 rounded border p-3" style={{ borderColor: CHROME.axisLine }}>
      <div className="mb-2 flex items-center gap-2">
        <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ backgroundColor: color }} />
        <span className="text-xs font-semibold uppercase tracking-wide" style={{ color: CHROME.textMuted }}>
          {title}
        </span>
      </div>
      <label className="mb-1 block text-xs" style={{ color: CHROME.textSecondary }}>
        Label
      </label>
      <input
        type="text"
        value={value.label}
        onChange={(e) => onChange({ ...value, label: e.target.value })}
        className="mb-2 w-full rounded border px-2 py-1.5 text-sm"
        style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
      />
      <label className="mb-1 block text-xs" style={{ color: CHROME.textSecondary }}>
        Region
      </label>
      <select
        value={value.region}
        onChange={(e) => {
          const newRegion = e.target.value;
          // Auto-sync the label to the region name -- but only while the
          // label still matches the *previous* region (i.e. the user
          // hasn't customized it away from the auto-derived value).
          // Otherwise switching Region silently leaves a stale label
          // (e.g. still reading "Western Europe" after switching to
          // "Sub-Saharan Africa"), which mislabels the whole comparison
          // with a region name that doesn't match the data shown.
          const labelMatchesOldRegion = value.label === (value.region || "All regions");
          const nextLabel = labelMatchesOldRegion ? newRegion || "All regions" : value.label;
          onChange({ ...value, region: newRegion, label: nextLabel });
        }}
        className="mb-2 w-full rounded border px-2 py-1.5 text-sm"
        style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
      >
        <option value="">All regions</option>
        {regions.map((r) => (
          <option key={r} value={r}>
            {r}
          </option>
        ))}
      </select>
      <label className="mb-1 block text-xs" style={{ color: CHROME.textSecondary }}>
        Year range
      </label>
      <div className="flex items-center gap-2">
        <select
          value={value.yearMin}
          onChange={(e) => onChange({ ...value, yearMin: Number(e.target.value) })}
          className="w-full rounded border px-2 py-1.5 text-sm"
          style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
        >
          {yearOptions.map((y) => (
            <option key={y} value={y} disabled={y > value.yearMax}>
              {y}
            </option>
          ))}
        </select>
        <span className="text-xs" style={{ color: CHROME.textMuted }}>
          to
        </span>
        <select
          value={value.yearMax}
          onChange={(e) => onChange({ ...value, yearMax: Number(e.target.value) })}
          className="w-full rounded border px-2 py-1.5 text-sm"
          style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
        >
          {yearOptions.map((y) => (
            <option key={y} value={y} disabled={y < value.yearMin}>
              {y}
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}

function buildDiffChart(response: ComparativeResponse): Data[] {
  const rows = [...response.metrics].reverse(); // Plotly horizontal bars render bottom-up
  return [
    {
      type: "bar",
      orientation: "h",
      x: rows.map((m) => m.pct_diff ?? 0),
      y: rows.map((m) => m.metric),
      marker: { color: rows.map((m) => ((m.pct_diff ?? 0) >= 0 ? GROUP_B_COLOR : GROUP_A_COLOR)) },
      hovertemplate: "%{y}<br>%{x:+.1f}%<extra></extra>",
    },
  ];
}

/**
 * Task D1: Comparative Analysis. The user defines two subsets (each an
 * optional Region + a year range) via `GroupEditor`; on submit, the
 * backend (`llm.comparative.compare_groups`) computes real per-metric
 * means for both groups and asks the LLM for a narrative -- the same
 * `llm.provider`/`generate_narrative` path as every other LLM call in
 * this app, not a separate one.
 *
 * The "side-by-side visualization" is a single diff chart (% difference
 * per metric, Group B relative to Group A) rather than two overlaid
 * charts -- the 7 wellbeing metrics sit on very different native scales
 * (Happiness Score ~0-8, GDP per Capita ~5-12 log, the rest ~0-1), so a
 * single normalized diff avoids a chart where some bars are invisible
 * next to others. Bar color still encodes *which group is higher* (blue
 * = Group A color, orange = Group B color), so the pairing is still
 * visible at a glance.
 */
export function ComparativeAnalysisSection() {
  const { meta } = useAppContext();
  const yearOptions = useMemo(() => {
    const list: number[] = [];
    for (let y = meta.year_min; y <= meta.year_max; y++) list.push(y);
    return list;
  }, [meta.year_min, meta.year_max]);

  const defaultRegionA = meta.regions.includes("Western Europe") ? "Western Europe" : (meta.regions[0] ?? "");
  const defaultRegionB = meta.regions.includes("South Asia")
    ? "South Asia"
    : (meta.regions[meta.regions.length - 1] ?? "");

  const [groupA, setGroupA] = useState<GroupFormState>({
    label: defaultRegionA || "Group A",
    region: defaultRegionA,
    yearMin: meta.year_min,
    yearMax: meta.year_max,
  });
  const [groupB, setGroupB] = useState<GroupFormState>({
    label: defaultRegionB || "Group B",
    region: defaultRegionB,
    yearMin: meta.year_min,
    yearMax: meta.year_max,
  });

  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState<ComparativeResponse | null>(null);
  const [requestError, setRequestError] = useState<string | null>(null);

  async function handleCompare() {
    setLoading(true);
    setRequestError(null);
    try {
      const toSpec = (g: GroupFormState): GroupSpecInput => ({
        label: g.label.trim() || "Group",
        region: g.region || null,
        year_min: g.yearMin,
        year_max: g.yearMax,
      });
      const res = await postComparativeAnalysis(toSpec(groupA), toSpec(groupB));
      setResponse(res);
    } catch (err) {
      setRequestError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rounded-lg p-4 shadow-sm" style={{ backgroundColor: CHROME.surface, border: `1px solid ${CHROME.border}` }}>
      <h2 className="mb-1 text-sm font-semibold" style={{ color: CHROME.textPrimary }}>
        Comparative Analysis
      </h2>
      <p className="mb-3 text-xs" style={{ color: CHROME.textMuted }}>
        Compare two subsets of the dataset — two regions, two time periods, or both — across every wellbeing factor.
      </p>

      <div className="mb-3 flex flex-col gap-3 sm:flex-row">
        <GroupEditor title="Group A" color={GROUP_A_COLOR} value={groupA} onChange={setGroupA} regions={meta.regions} yearOptions={yearOptions} />
        <GroupEditor title="Group B" color={GROUP_B_COLOR} value={groupB} onChange={setGroupB} regions={meta.regions} yearOptions={yearOptions} />
      </div>

      <button
        type="button"
        onClick={handleCompare}
        disabled={loading}
        className="rounded px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        style={{ backgroundColor: CATEGORICAL[0] }}
      >
        {loading ? "Comparing…" : "Compare"}
      </button>

      {requestError && (
        <p className="mt-3 text-sm" style={{ color: STATUS.critical }}>
          {requestError}
        </p>
      )}

      {response && (
        <div className="mt-4">
          {response.error ? (
            <p className="text-sm" style={{ color: STATUS.critical }}>
              {response.error}
            </p>
          ) : (
            <>
              <p className="mb-2 text-xs" style={{ color: CHROME.textMuted }}>
                {response.group_a_label} (n={response.group_a_n}) vs {response.group_b_label} (n={response.group_b_n})
                — % difference per metric, {response.group_b_label} relative to {response.group_a_label}.
              </p>
              <Plot
                data={buildDiffChart(response)}
                layout={{
                  ...baseLayout(),
                  margin: { l: 150, r: 40, t: 10, b: 40 },
                  xaxis: { ...baseLayout().xaxis, title: { text: "% difference" }, zeroline: true },
                  yaxis: { ...baseLayout().yaxis, automargin: true },
                }}
                config={PLOT_CONFIG}
                style={{ width: "100%", height: "300px" }}
                useResizeHandler
              />
              {response.narrative && (
                <div className="mt-3">
                  <MarkdownView markdown={response.narrative} />
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
