import { useMemo, useState } from "react";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { useAppContext } from "../state/AppContext";

interface FilterPanelProps {
  isOpen: boolean;
  onClose: () => void;
}

/** Global, immediately-applied filter controls shared by every dashboard tab. */
export function FilterPanel({ isOpen, onClose }: FilterPanelProps) {
  const { meta, filters, setYearRange, setRegions, setCountries, resetFilters } = useAppContext();
  const [countrySearch, setCountrySearch] = useState("");

  const years = useMemo(() => {
    const list: number[] = [];
    for (let y = meta.year_min; y <= meta.year_max; y++) list.push(y);
    return list;
  }, [meta.year_min, meta.year_max]);

  const filteredCountries = useMemo(() => {
    const q = countrySearch.trim().toLowerCase();
    if (!q) return meta.countries;
    return meta.countries.filter((country) => country.toLowerCase().includes(q));
  }, [meta.countries, countrySearch]);

  const toggleRegion = (region: string) => {
    if (filters.regions.includes(region)) {
      setRegions(filters.regions.filter((current) => current !== region));
    } else {
      setRegions([...filters.regions, region]);
    }
  };

  const hasCustomYearRange = filters.yearMin !== meta.year_min || filters.yearMax !== meta.year_max;
  const activeFilterCount = filters.regions.length + filters.countries.length + (hasCustomYearRange ? 1 : 0);

  // `isOpen` only means anything for the <=900px drawer presentation --
  // on desktop the sidebar is always live, so `inert` must never apply
  // there even though `isOpen` defaults to false (it's a mobile-only flag).
  const isDrawerMode = useMediaQuery("(max-width: 900px)");

  return (
    <aside
      className={`filter-panel flex flex-col lg:shrink-0 ${isOpen ? "open" : ""}`}
      inert={isDrawerMode && !isOpen ? true : undefined}
    >
      <div className="filter-panel-head">
        <span>Filters</span>
        <button type="button" className="nav-drawer-close" aria-label="Close filters" onClick={onClose}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" strokeLinecap="round" /></svg>
        </button>
      </div>
      <div className="filter-scroll flex flex-col gap-6 overflow-y-auto pr-1">
        <div className="filter-group">
          <div className="sidebar-label mb-2.5 flex items-center justify-between">
            <span>Year range</span>
            <button type="button" onClick={resetFilters} className="font-medium normal-case tracking-normal text-[var(--accent)]">
              Reset{activeFilterCount > 0 ? ` · ${activeFilterCount}` : ""}
            </button>
          </div>
          <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2">
            <select
              aria-label="Start year"
              className="control w-full px-2.5 py-1.5 text-[15px]"
              value={filters.yearMin}
              onChange={(event) => setYearRange(Number(event.target.value), Math.max(filters.yearMax, Number(event.target.value)))}
            >
              {years.map((year) => (
                <option key={year} value={year} disabled={year > filters.yearMax}>
                  {year}
                </option>
              ))}
            </select>
            <span className="text-[13px] text-[var(--text-secondary)]">to</span>
            <select
              aria-label="End year"
              className="control w-full px-2.5 py-1.5 text-[15px]"
              value={filters.yearMax}
              onChange={(event) => setYearRange(Math.min(filters.yearMin, Number(event.target.value)), Number(event.target.value))}
            >
              {years.map((year) => (
                <option key={year} value={year} disabled={year < filters.yearMin}>
                  {year}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="filter-group">
          <div className="sidebar-label mb-2.5 flex items-center justify-between">
            <span>Region</span>
            {filters.regions.length > 0 && (
              <span className="font-medium normal-case tracking-normal text-[var(--accent)]">{filters.regions.length} selected</span>
            )}
          </div>
          <div className="max-h-60 overflow-y-auto">
            {meta.regions.map((region) => (
              <label key={region} className="filter-option flex cursor-pointer items-start gap-2.5 px-1 py-1.5 text-[15px] leading-[1.35]">
                <input
                  type="checkbox"
                  className="mt-0.5 shrink-0"
                  checked={filters.regions.includes(region)}
                  onChange={() => toggleRegion(region)}
                />
                <span className="text-[var(--text-primary)]">{region}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="filter-group">
          <div className="sidebar-label mb-2.5 flex items-center justify-between">
            <span>Country</span>
            {filters.countries.length > 0 && (
              <span className="font-medium normal-case tracking-normal text-[var(--accent)]">{filters.countries.length} selected</span>
            )}
          </div>
          <div className="relative mb-2">
            <svg viewBox="0 0 24 24" className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--text-tertiary)] opacity-70" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <circle cx="11" cy="11" r="7" />
              <path d="m21 21-4.3-4.3" strokeLinecap="round" />
            </svg>
            <input
              type="search"
              aria-label="Search countries"
              placeholder="Search countries…"
              value={countrySearch}
              onChange={(event) => setCountrySearch(event.target.value)}
              className="control w-full py-1.5 pl-8 pr-3 text-[15px]"
            />
          </div>
          <select
            multiple
            size={8}
            aria-label="Countries"
            className="control country-select h-44 w-full px-1.5 py-1.5 text-[14.5px]"
            value={filters.countries}
            onChange={(event) => setCountries(Array.from(event.target.selectedOptions, (option) => option.value))}
          >
            {filteredCountries.map((country) => (
              <option key={country} value={country} className="rounded-md px-2 py-1">
                {country}
              </option>
            ))}
          </select>
          <p className="mt-2 text-[13px] leading-[1.45] text-[var(--text-secondary)]">Hold Ctrl or Command to select multiple countries.</p>
        </div>
      </div>
      <div className="filter-panel-foot">
        <p>© 2026 Samaun Rezvi. All rights reserved.</p>
      </div>
    </aside>
  );
}
