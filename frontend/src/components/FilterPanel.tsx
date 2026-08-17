import { useMemo, useState } from "react";
import { useAppContext } from "../state/AppContext";
import { CHROME } from "../theme/colors";

/**
 * The global filter panel (Task C1): Year range, Region multi-select,
 * Country multi-select. Reads/writes the shared `AppContext` filter
 * state directly, so every change here is immediately visible to every
 * chart on every tab -- there is no separate "apply" step and no
 * per-chart filter state to fall out of sync.
 */
export function FilterPanel() {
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
    return meta.countries.filter((c) => c.toLowerCase().includes(q));
  }, [meta.countries, countrySearch]);

  const toggleRegion = (region: string) => {
    if (filters.regions.includes(region)) {
      setRegions(filters.regions.filter((r) => r !== region));
    } else {
      setRegions([...filters.regions, region]);
    }
  };

  const activeFilterCount = filters.regions.length + filters.countries.length;

  return (
    <aside
      className="flex w-full flex-col gap-5 rounded-lg p-4 shadow-sm lg:w-72 lg:shrink-0"
      style={{ backgroundColor: CHROME.surface, border: `1px solid ${CHROME.border}` }}
    >
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold" style={{ color: CHROME.textPrimary }}>
          Filters
        </h2>
        <button
          type="button"
          onClick={resetFilters}
          className="text-xs underline"
          style={{ color: CHROME.textMuted }}
        >
          Reset {activeFilterCount > 0 ? `(${activeFilterCount})` : ""}
        </button>
      </div>

      {/* Year range */}
      <div>
        <label className="mb-1.5 block text-xs font-medium" style={{ color: CHROME.textSecondary }}>
          Year range
        </label>
        <div className="flex items-center gap-2">
          <select
            className="w-full rounded border px-2 py-1.5 text-sm"
            style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
            value={filters.yearMin}
            onChange={(e) => setYearRange(Number(e.target.value), Math.max(filters.yearMax, Number(e.target.value)))}
          >
            {years.map((y) => (
              <option key={y} value={y} disabled={y > filters.yearMax}>
                {y}
              </option>
            ))}
          </select>
          <span className="text-xs" style={{ color: CHROME.textMuted }}>
            to
          </span>
          <select
            className="w-full rounded border px-2 py-1.5 text-sm"
            style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
            value={filters.yearMax}
            onChange={(e) => setYearRange(Math.min(filters.yearMin, Number(e.target.value)), Number(e.target.value))}
          >
            {years.map((y) => (
              <option key={y} value={y} disabled={y < filters.yearMin}>
                {y}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Region multi-select */}
      <div>
        <label className="mb-1.5 block text-xs font-medium" style={{ color: CHROME.textSecondary }}>
          Region {filters.regions.length > 0 && `(${filters.regions.length} selected)`}
        </label>
        <div
          className="max-h-40 overflow-y-auto rounded border p-1.5"
          style={{ borderColor: CHROME.axisLine }}
        >
          {meta.regions.map((region) => (
            <label key={region} className="flex cursor-pointer items-center gap-2 rounded px-1 py-1 text-sm hover:bg-black/[0.03]">
              <input
                type="checkbox"
                checked={filters.regions.includes(region)}
                onChange={() => toggleRegion(region)}
              />
              <span style={{ color: CHROME.textPrimary }}>{region}</span>
            </label>
          ))}
        </div>
      </div>

      {/* Country multi-select */}
      <div>
        <label className="mb-1.5 block text-xs font-medium" style={{ color: CHROME.textSecondary }}>
          Country {filters.countries.length > 0 && `(${filters.countries.length} selected)`}
        </label>
        <input
          type="text"
          placeholder="Search countries…"
          value={countrySearch}
          onChange={(e) => setCountrySearch(e.target.value)}
          className="mb-1.5 w-full rounded border px-2 py-1 text-sm"
          style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
        />
        <select
          multiple
          size={8}
          className="w-full rounded border px-2 py-1 text-sm"
          style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
          value={filters.countries}
          onChange={(e) => setCountries(Array.from(e.target.selectedOptions, (o) => o.value))}
        >
          {filteredCountries.map((country) => (
            <option key={country} value={country}>
              {country}
            </option>
          ))}
        </select>
        <p className="mt-1 text-[11px]" style={{ color: CHROME.textMuted }}>
          Ctrl/Cmd-click to select multiple.
        </p>
      </div>
    </aside>
  );
}
