import type { RefObject } from "react";
import { useAppContext } from "../state/AppContext";

/**
 * Mobile/tablet-only entry point into the filter drawer (<=900px, hidden
 * via CSS on desktop where FilterPanel already sits open in the sidebar).
 * Lives in the top bar next to the nav-menu/appearance buttons -- a
 * compact icon with a count badge, not a full-width pill competing with
 * the page's actual content for the first screenful of space.
 */
export function FilterTrigger({ onOpen, triggerRef }: { onOpen: () => void; triggerRef: RefObject<HTMLButtonElement | null> }) {
  const { meta, filters } = useAppContext();
  const hasCustomYearRange = filters.yearMin !== meta.year_min || filters.yearMax !== meta.year_max;
  const count = filters.regions.length + filters.countries.length + (hasCustomYearRange ? 1 : 0);

  return (
    <button type="button" ref={triggerRef} className="filter-trigger" aria-label="Open filters" onClick={onOpen}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M7 12h10M10 18h4" strokeLinecap="round" /></svg>
      {count > 0 && <span className="filter-trigger-badge">{count}</span>}
    </button>
  );
}
