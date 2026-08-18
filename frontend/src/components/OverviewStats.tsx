import { useEffect, useState } from "react";
import { fetchAggregate, fetchAnomalyScan, fetchCorrelation } from "../api/client";
import { useAppContext } from "../state/AppContext";

interface Stats {
  avgHappiness: number | null;
  avgHappinessStartYear: number | null;
  correlation: number | null;
  outlierCount: number;
  outlierTotal: number;
}

/**
 * Three real stat cards for the Overview tab, matching the reference's
 * card pattern. All three numbers come from existing, already-verified
 * endpoints -- no backend changes:
 *
 * - Avg. happiness score + change since the start of the active year
 *   range: two `fetchAggregate` calls (empty group_by = one aggregate
 *   row over the whole filtered set), both filter-reactive.
 * - GDP <-> happiness correlation: pulled from the same
 *   `fetchCorrelation` response the correlation heatmap already fetches,
 *   filter-reactive.
 * - Flagged outliers (IQR): `fetchAnomalyScan` on Happiness Score. This
 *   endpoint has no filter parameters (Task D2's scope), so this one
 *   number is dataset-wide, not filtered -- labeled as such rather than
 *   implying it reacts to the filter panel like the other two.
 */
export function OverviewStats() {
  const { filters } = useAppContext();
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);

    const overallPromise = fetchAggregate({
      groupBy: [],
      metrics: { "Happiness Score": "mean" },
      filters,
    });
    const startYearPromise = fetchAggregate({
      groupBy: [],
      metrics: { "Happiness Score": "mean" },
      filters: { ...filters, yearMax: filters.yearMin },
    });
    const correlationPromise = fetchCorrelation(filters);
    const outlierPromise = fetchAnomalyScan("Happiness Score");

    Promise.all([overallPromise, startYearPromise, correlationPromise, outlierPromise])
      .then(([overall, startYear, correlation, outliers]) => {
        if (cancelled) return;
        const avgHappiness = (overall.records[0]?.["Happiness Score"] as number | null) ?? null;
        const avgHappinessStartYear = (startYear.records[0]?.["Happiness Score"] as number | null) ?? null;
        const hIdx = correlation.columns.indexOf("Happiness Score");
        const gIdx = correlation.columns.indexOf("GDP per Capita");
        const correlationValue = hIdx >= 0 && gIdx >= 0 ? correlation.matrix[hIdx][gIdx] : null;
        setStats({
          avgHappiness,
          avgHappinessStartYear,
          correlation: correlationValue,
          outlierCount: outliers.total_outliers,
          outlierTotal: outliers.points.length,
        });
      })
      .catch(() => !cancelled && setStats(null))
      .finally(() => !cancelled && setLoading(false));

    return () => {
      cancelled = true;
    };
  }, [filters]);

  const delta =
    stats?.avgHappiness != null && stats.avgHappinessStartYear
      ? ((stats.avgHappiness - stats.avgHappinessStartYear) / stats.avgHappinessStartYear) * 100
      : null;

  const correlationLabel =
    stats?.correlation == null
      ? null
      : Math.abs(stats.correlation) >= 0.7
        ? `Strong ${stats.correlation >= 0 ? "positive" : "negative"}`
        : Math.abs(stats.correlation) >= 0.3
          ? `Moderate ${stats.correlation >= 0 ? "positive" : "negative"}`
          : "Weak";

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      <div className="chart-card surface-card p-5">
        <p className="stat-note">Avg. happiness score</p>
        {loading || stats?.avgHappiness == null ? (
          <div className="h-[34px] w-16 animate-pulse rounded bg-[var(--border-strong)]" aria-hidden="true" />
        ) : (
          <>
            <p className="stat-value">{stats.avgHappiness.toFixed(2)}</p>
            {delta != null && (
              <span className={`stat-delta ${delta >= 0 ? "up" : "down"}`}>
                {delta >= 0 ? "▲" : "▼"} {Math.abs(delta).toFixed(1)}% since {filters.yearMin}
              </span>
            )}
          </>
        )}
      </div>

      <div className="chart-card surface-card p-5">
        <p className="stat-note">GDP ↔ happiness correlation</p>
        {loading || stats?.correlation == null ? (
          <div className="h-[34px] w-16 animate-pulse rounded bg-[var(--border-strong)]" aria-hidden="true" />
        ) : (
          <>
            <p className="stat-value">{stats.correlation.toFixed(2)}</p>
            {correlationLabel && (
              <span className={`stat-delta ${stats.correlation >= 0 ? "up" : "down"}`}>{correlationLabel}</span>
            )}
          </>
        )}
      </div>

      <div className="chart-card surface-card p-5">
        <p className="stat-note">Flagged outliers (IQR)</p>
        {loading || !stats ? (
          <div className="h-[34px] w-16 animate-pulse rounded bg-[var(--border-strong)]" aria-hidden="true" />
        ) : (
          <>
            <p className="stat-value">{stats.outlierCount}</p>
            <p className="stat-label">
              {((stats.outlierCount / Math.max(stats.outlierTotal, 1)) * 100).toFixed(2)}% of all rows (dataset-wide, not filtered)
            </p>
          </>
        )}
      </div>
    </div>
  );
}
