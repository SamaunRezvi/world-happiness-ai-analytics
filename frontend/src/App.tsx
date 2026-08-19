import { useEffect, useRef, useState } from "react";
import { fetchMeta } from "./api/client";
import { FilterPanel } from "./components/FilterPanel";
import { FilterTrigger } from "./components/FilterTrigger";
import { AppProvider } from "./state/AppContext";
import type { MetaResponse } from "./api/types";
import { AdvancedTab } from "./tabs/AdvancedTab";
import { AIAssistantTab } from "./tabs/AIAssistantTab";
import { ExplorationTab } from "./tabs/ExplorationTab";
import { OverviewTab } from "./tabs/OverviewTab";
import { STATUS } from "./theme/colors";

type TabId = "overview" | "exploration" | "ai" | "advanced";
type Appearance = "light" | "dark";

const TABS: { id: TabId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "exploration", label: "Exploration" },
  { id: "ai", label: "AI Assistant" },
  { id: "advanced", label: "Advanced" },
];

function App() {
  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Tab selection persists across filter/chart interactions within this session.
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [navOpen, setNavOpen] = useState(false);
  const [filterOpen, setFilterOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const filterButtonRef = useRef<HTMLButtonElement>(null);
  const [appearance, setAppearance] = useState<Appearance>(() => {
    const saved = window.localStorage.getItem("dashboard-appearance");
    if (saved === "light" || saved === "dark") return saved;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  });

  useEffect(() => {
    document.documentElement.dataset.theme = appearance;
    window.localStorage.setItem("dashboard-appearance", appearance);
  }, [appearance]);

  useEffect(() => {
    fetchMeta()
      .then(setMeta)
      .catch((err: Error) => setError(err.message));
  }, []);

  // Nav/filter drawers: lock background scroll while either is open, close
  // on Escape, and return focus to whichever button opened it so keyboard
  // users aren't stranded.
  useEffect(() => {
    if (!navOpen && !filterOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (navOpen) setNavOpen(false);
      if (filterOpen) setFilterOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [navOpen, filterOpen]);

  const selectTab = (tab: TabId) => {
    setActiveTab(tab);
    setNavOpen(false);
  };

  const openNav = () => {
    setFilterOpen(false);
    setNavOpen(true);
  };

  const closeNav = () => {
    setNavOpen(false);
    menuButtonRef.current?.focus();
  };

  const openFilters = () => {
    setNavOpen(false);
    setFilterOpen(true);
  };

  const closeFilters = () => {
    setFilterOpen(false);
    filterButtonRef.current?.focus();
  };

  if (error) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <div className="surface-card max-w-md p-8 text-center">
          <div className="mx-auto mb-5 flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-xl" aria-hidden="true">
            !
          </div>
          <p className="mb-2 text-base font-semibold" style={{ color: STATUS.critical }}>
            Could not load the dashboard
          </p>
          <p className="text-[15px] text-[var(--text-secondary)]">{error}</p>
          <p className="mt-4 text-sm text-[var(--text-muted)]">
            Make sure the Flask backend is running: <code>python run.py</code> in <code>backend/</code>.
          </p>
        </div>
      </div>
    );
  }

  if (!meta) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="flex flex-col items-center gap-4 text-[15px] text-[var(--text-muted)]">
          <div className="loading-dots" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <p>Preparing your dashboard…</p>
        </div>
      </div>
    );
  }

  return (
    <AppProvider meta={meta}>
      <div className="app-shell">
        <div className="topbar">
          <header className="app-header">
            <div className="app-header-start">
              <button
                type="button"
                ref={menuButtonRef}
                className="nav-menu-button"
                aria-label="Open navigation menu"
                aria-haspopup="dialog"
                aria-expanded={navOpen}
                onClick={openNav}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" strokeLinecap="round" /></svg>
              </button>
              <div className="brand">
                <span className="brand-mark" aria-hidden="true">W</span>
                World Happiness <span className="brand-sub">Analytics</span>
              </div>
            </div>
            <nav className="primary-nav" aria-label="Dashboard sections">
              <div role="tablist">
                {TABS.map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={activeTab === tab.id}
                    aria-controls={`panel-${tab.id}`}
                    onClick={() => setActiveTab(tab.id)}
                    className="primary-nav-button"
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </nav>
            <div className="topbar-actions">
              <span className="meta-pill tabular-nums">
                {meta.year_min}–{meta.year_max}
                <span className="meta-pill-detail"> · {meta.row_count.toLocaleString()} rows</span>
              </span>
              <FilterTrigger onOpen={openFilters} triggerRef={filterButtonRef} />
              <button
                type="button"
                className="appearance-toggle"
                aria-label={`Switch to ${appearance === "light" ? "dark" : "light"} appearance`}
                title="Toggle appearance"
                onClick={() => setAppearance((current) => (current === "light" ? "dark" : "light"))}
              >
                {appearance === "light" ? (
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 15.2A8.6 8.6 0 0 1 8.8 3.5 8.7 8.7 0 1 0 20.5 15.2Z" /></svg>
                ) : (
                  <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3.5" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>
                )}
              </button>
            </div>
          </header>

        </div>

        <div className={`nav-drawer-backdrop ${navOpen ? "open" : ""}`} onClick={closeNav} aria-hidden="true" />
        <div
          className={`nav-drawer ${navOpen ? "open" : ""}`}
          role="dialog"
          aria-modal="true"
          aria-label="Dashboard sections"
          inert={navOpen ? undefined : true}
        >
          <div className="nav-drawer-head">
            <div className="brand">
              <span className="brand-mark" aria-hidden="true">W</span>
              World Happiness
            </div>
            <button type="button" className="nav-drawer-close" aria-label="Close navigation menu" onClick={closeNav}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" strokeLinecap="round" /></svg>
            </button>
          </div>
          <nav aria-label="Dashboard sections" className="nav-drawer-list">
            {TABS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.id}
                aria-controls={`panel-${tab.id}`}
                onClick={() => selectTab(tab.id)}
                className="nav-drawer-item"
              >
                {tab.label}
                {activeTab === tab.id && (
                  <svg viewBox="0 0 24 24" aria-hidden="true" className="nav-drawer-check"><path d="m5 12.5 4.5 4.5L19 7" strokeLinecap="round" strokeLinejoin="round" /></svg>
                )}
              </button>
            ))}
          </nav>
          <div className="nav-drawer-foot">
            <span className="meta-pill tabular-nums">
              {meta.year_min}–{meta.year_max} · {meta.row_count.toLocaleString()} rows
            </span>
          </div>
        </div>

        <div className={`filter-drawer-backdrop ${filterOpen ? "open" : ""}`} onClick={closeFilters} aria-hidden="true" />

        <div className="workspace">
          <FilterPanel isOpen={filterOpen} onClose={closeFilters} />
          <main id={`panel-${activeTab}`} role="tabpanel" className="content-pane">
            {activeTab === "overview" && <OverviewTab />}
            {activeTab === "exploration" && <ExplorationTab />}
            {activeTab === "ai" && <AIAssistantTab />}
            {activeTab === "advanced" && <AdvancedTab />}
          </main>
        </div>
      </div>
    </AppProvider>
  );
}

export default App;
