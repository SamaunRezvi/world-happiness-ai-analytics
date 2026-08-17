import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import type { FilterState, MetaResponse } from "../api/types";

interface AppContextValue {
  meta: MetaResponse;
  filters: FilterState;
  setYearRange: (yearMin: number, yearMax: number) => void;
  setRegions: (regions: string[]) => void;
  setCountries: (countries: string[]) => void;
  resetFilters: () => void;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

/**
 * Holds the dataset metadata (fetched once) and the global filter panel
 * state (Year range / Region / Country). Every chart reads `filters` from
 * here via `useAppContext()` -- there is exactly one source of truth for
 * "what's currently filtered", so a filter change re-renders every chart
 * that consumes it, satisfying Task C1's "affect all charts simultaneously"
 * requirement without each chart having to be told about the others.
 */
export function AppProvider({ meta, children }: { meta: MetaResponse; children: ReactNode }) {
  const [filters, setFilters] = useState<FilterState>({
    yearMin: meta.year_min,
    yearMax: meta.year_max,
    regions: [],
    countries: [],
  });

  const value = useMemo<AppContextValue>(
    () => ({
      meta,
      filters,
      setYearRange: (yearMin, yearMax) => setFilters((f) => ({ ...f, yearMin, yearMax })),
      setRegions: (regions) => setFilters((f) => ({ ...f, regions })),
      setCountries: (countries) => setFilters((f) => ({ ...f, countries })),
      resetFilters: () =>
        setFilters({ yearMin: meta.year_min, yearMax: meta.year_max, regions: [], countries: [] }),
    }),
    [meta, filters],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useAppContext(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useAppContext must be used within an AppProvider");
  }
  return ctx;
}
