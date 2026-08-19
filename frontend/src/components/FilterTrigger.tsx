import type { RefObject } from "react";
import { useAppContext } from "../state/AppContext";

/**
 * Mobile/tablet-only entry point into the filter drawer (<=900px, hidden
 * via CSS on desktop where FilterPanel already sits open in the sidebar).
 * Surfaces the active-filter count so the drawer's contents are never a
 * surprise.
 */
export function FilterTrigger({ onOpen, triggerRef }: { onOpen: () => void; triggerRef: RefObject<HTMLButtonElement | null> }) {
  const { meta, filters } = useAppContext();
  const hasCustomYearRange = filters.yearMin !== meta.year_min || filters.yearMax !== meta.year_max;
  const count = filters.regions.length + filters.countries.length + (hasCustomYearRange ? 1 : 0);

  return (
    <button type="button" ref={triggerRef} className="filter-trigger" onClick={onOpen}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M7 12h10M10 18h4" strokeLinecap="round" /></svg>
      Filters
      {count > 0 && <span className="filter-trigger-badge">{count}</span>}
    </button>
  );
}
