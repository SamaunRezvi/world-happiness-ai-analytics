import { useEffect, useState } from "react";
import { fetchMeta } from "./api/client";
import { FilterPanel } from "./components/FilterPanel";
import { AppProvider } from "./state/AppContext";
import type { MetaResponse } from "./api/types";
import { AdvancedTab } from "./tabs/AdvancedTab";
import { AIAssistantTab } from "./tabs/AIAssistantTab";
import { ExplorationTab } from "./tabs/ExplorationTab";
import { OverviewTab } from "./tabs/OverviewTab";
import { CHROME, STATUS } from "./theme/colors";

type TabId = "overview" | "exploration" | "ai" | "advanced";

const TABS: { id: TabId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "exploration", label: "Exploration" },
  { id: "ai", label: "AI Assistant" },
  { id: "advanced", label: "Advanced" },
];

function App() {
  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Tab selection lives here (persists across filter/chart interactions
  // within the session, resets only on a full page reload -- no
  // localStorage per this app's scope).
  const [activeTab, setActiveTab] = useState<TabId>("overview");

  useEffect(() => {
    fetchMeta()
      .then(setMeta)
      .catch((err: Error) => setError(err.message));
  }, []);

  if (error) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6" style={{ backgroundColor: CHROME.pagePlane }}>
        <div className="max-w-md rounded-lg p-6 text-center shadow-sm" style={{ backgroundColor: CHROME.surface }}>
          <p className="mb-2 text-sm font-semibold" style={{ color: STATUS.critical }}>
            Could not load the dashboard
          </p>
          <p className="text-sm" style={{ color: CHROME.textMuted }}>
            {error}
          </p>
          <p className="mt-3 text-xs" style={{ color: CHROME.textMuted }}>
            Make sure the Flask backend is running: <code>python run.py</code> in <code>backend/</code>.
          </p>
        </div>
      </div>
    );
  }

  if (!meta) {
    return (
      <div className="flex min-h-screen items-center justify-center" style={{ backgroundColor: CHROME.pagePlane }}>
        <p className="text-sm" style={{ color: CHROME.textMuted }}>
          Loading dashboard…
        </p>
      </div>
    );
  }

  return (
    <AppProvider meta={meta}>
      <div className="min-h-screen" style={{ backgroundColor: CHROME.pagePlane }}>
        <header className="border-b px-6 py-4" style={{ backgroundColor: CHROME.surface, borderColor: CHROME.border }}>
          <h1 className="text-lg font-semibold" style={{ color: CHROME.textPrimary }}>
            World Happiness Report Dashboard
          </h1>
          <p className="text-xs" style={{ color: CHROME.textMuted }}>
            {meta.row_count.toLocaleString()} country-year observations · {meta.year_min}–{meta.year_max}
          </p>
        </header>

        <nav className="flex gap-1 border-b px-6" style={{ backgroundColor: CHROME.surface, borderColor: CHROME.border }}>
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className="border-b-2 px-4 py-2.5 text-sm font-medium transition-colors"
              style={
                activeTab === tab.id
                  ? { borderColor: "#2a78d6", color: "#0b0b0b" }
                  : { borderColor: "transparent", color: CHROME.textMuted }
              }
            >
              {tab.label}
            </button>
          ))}
        </nav>

        <main className="mx-auto flex max-w-[1600px] flex-col gap-4 p-6 lg:flex-row">
          <FilterPanel />
          <div className="min-w-0 flex-1">
            {activeTab === "overview" && <OverviewTab />}
            {activeTab === "exploration" && <ExplorationTab />}
            {activeTab === "ai" && <AIAssistantTab />}
            {activeTab === "advanced" && <AdvancedTab />}
          </div>
        </main>
      </div>
    </AppProvider>
  );
}

export default App;
