import type { ReactNode } from "react";
import { CHROME, STATUS } from "../theme/colors";

interface ChartContainerProps {
  title: string;
  subtitle?: string;
  loading: boolean;
  error: string | null;
  children: ReactNode;
}

/** Consistent chart framing and loading/error states for every dashboard view. */
export function ChartContainer({ title, subtitle, loading, error, children }: ChartContainerProps) {
  return (
    <section className="chart-card surface-card interactive-card overflow-hidden p-5 sm:p-6">
      <div className="mb-1 flex items-start justify-between gap-4">
        <h3 className="text-[17px] font-semibold leading-5 tracking-[-0.02em]" style={{ color: CHROME.textPrimary }}>
          {title}
        </h3>
      </div>
      {subtitle && (
        <p className="mb-3 max-w-3xl text-[12.5px] leading-[1.55]" style={{ color: CHROME.textMuted }}>
          {subtitle}
        </p>
      )}
      <div className="relative min-h-[340px]" aria-busy={loading}>
        {loading && (
          <div className="chart-loading flex items-center justify-center text-sm font-medium" style={{ color: CHROME.textMuted }}>
            <span className="rounded-full bg-white/75 px-3 py-1.5 shadow-sm backdrop-blur-sm">Loading chart…</span>
          </div>
        )}
        {error && !loading && (
          <div className="absolute inset-0 flex items-center justify-center px-4 text-center text-[15px]" style={{ color: STATUS.critical }}>
            {error}
          </div>
        )}
        {!loading && !error && children}
      </div>
    </section>
  );
}
