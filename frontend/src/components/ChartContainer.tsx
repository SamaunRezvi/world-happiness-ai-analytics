import type { ReactNode } from "react";
import { CHROME, STATUS } from "../theme/colors";

interface ChartContainerProps {
  title: string;
  subtitle?: string;
  loading: boolean;
  error: string | null;
  children: ReactNode;
}

/**
 * Consistent card chrome for every chart: title, optional subtitle
 * (used for unit/normalization caveats -- e.g. "GDP per Capita is a
 * normalized index, not USD"), and a loading/error state so no chart
 * silently shows stale or broken data.
 */
export function ChartContainer({ title, subtitle, loading, error, children }: ChartContainerProps) {
  return (
    <div
      className="rounded-lg p-4 shadow-sm"
      style={{ backgroundColor: CHROME.surface, border: `1px solid ${CHROME.border}` }}
    >
      <h3 className="text-sm font-semibold" style={{ color: CHROME.textPrimary }}>
        {title}
      </h3>
      {subtitle && (
        <p className="mb-2 text-xs" style={{ color: CHROME.textMuted }}>
          {subtitle}
        </p>
      )}
      <div className="relative min-h-[340px]">
        {loading && (
          <div
            className="absolute inset-0 flex items-center justify-center text-sm"
            style={{ color: CHROME.textMuted }}
          >
            Loading…
          </div>
        )}
        {error && !loading && (
          <div
            className="absolute inset-0 flex items-center justify-center px-4 text-center text-sm"
            style={{ color: STATUS.critical }}
          >
            {error}
          </div>
        )}
        {!loading && !error && children}
      </div>
    </div>
  );
}
