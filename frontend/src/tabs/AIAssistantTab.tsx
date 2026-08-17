import { useEffect, useRef, useState } from "react";
import Plotly from "plotly.js-dist-min";
import { exportDocx, exportPdf, postAiQuery, postAiReset } from "../api/client";
import type { AiQueryResponse, ExportPayload } from "../api/types";
import { AiResultChart } from "../components/AiResultChart";
import { MarkdownView } from "../components/MarkdownView";
import { useAppContext } from "../state/AppContext";
import { CATEGORICAL, CHROME, STATUS } from "../theme/colors";

interface HistoryTurn {
  question: string;
  answer: string;
}

const HISTORY_LIMIT = 5;

/**
 * Task C3: natural-language query box wired to the backend's LLM pipeline
 * (Task B2), with an AI-selected chart (auto-picked from the result's
 * shape, user-overridable) and a one-sentence caption. Task C4's PDF/Word
 * export buttons attach to the same response.
 *
 * Questions run against the dashboard's current global filter state (the
 * FilterPanel in App.tsx), same as every chart tab -- see
 * `backend/api/ai_routes.py` for how that's applied server-side.
 */
export function AIAssistantTab() {
  const { filters } = useAppContext();
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [response, setResponse] = useState<AiQueryResponse | null>(null);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryTurn[]>([]);
  const [exporting, setExporting] = useState<"pdf" | "docx" | null>(null);
  const graphDivRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!loading) return;
    const start = Date.now();
    setElapsedMs(0);
    const id = setInterval(() => setElapsedMs(Date.now() - start), 100);
    return () => clearInterval(id);
  }, [loading]);

  async function handleAsk() {
    const q = question.trim();
    if (!q || loading) return;
    setLoading(true);
    setRequestError(null);
    graphDivRef.current = null;
    try {
      const res = await postAiQuery(q, filters);
      setResponse(res);
      if (res.formatted_answer) {
        setHistory((h) => [...h, { question: q, answer: res.formatted_answer as string }].slice(-HISTORY_LIMIT));
      }
      setQuestion("");
    } catch (err) {
      setRequestError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function handleReset() {
    try {
      await postAiReset();
    } catch {
      // Best-effort -- still clear local state even if the request itself failed.
    }
    setHistory([]);
    setResponse(null);
    setRequestError(null);
  }

  async function handleExport(kind: "pdf" | "docx") {
    if (!response?.formatted_answer) return;
    setExporting(kind);
    try {
      let chartImageBase64: string | null = null;
      const chartType = response.chart?.chart_type;
      if (graphDivRef.current && chartType && chartType !== "table" && chartType !== "none") {
        chartImageBase64 = await Plotly.toImage(graphDivRef.current as never, { format: "png", width: 900, height: 500 });
      }
      const payload: ExportPayload = {
        question: response.question,
        narrative_markdown: response.formatted_answer,
        chart_image_base64: chartImageBase64,
        chart_caption: response.chart?.caption ?? null,
        filters,
      };
      const blob = kind === "pdf" ? await exportPdf(payload) : await exportDocx(payload);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = kind === "pdf" ? "happiness-report-analysis.pdf" : "happiness-report-analysis.docx";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setRequestError((err as Error).message);
    } finally {
      setExporting(null);
    }
  }

  const filterSummary = [
    `${filters.yearMin}–${filters.yearMax}`,
    filters.regions.length > 0 ? `${filters.regions.length} region(s)` : null,
    filters.countries.length > 0 ? `${filters.countries.length} countr${filters.countries.length === 1 ? "y" : "ies"}` : null,
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-lg p-4 shadow-sm" style={{ backgroundColor: CHROME.surface, border: `1px solid ${CHROME.border}` }}>
        <div className="flex gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") handleAsk();
            }}
            placeholder="Ask a question about the dataset, e.g. “Which region has the highest happiness score?”"
            className="flex-1 rounded border px-3 py-2 text-sm"
            style={{ borderColor: CHROME.axisLine, color: CHROME.textPrimary }}
            disabled={loading}
          />
          <button
            type="button"
            onClick={handleAsk}
            disabled={loading || !question.trim()}
            className="shrink-0 rounded px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            style={{ backgroundColor: CATEGORICAL[0] }}
          >
            {loading ? `Thinking… ${(elapsedMs / 1000).toFixed(1)}s` : "Ask"}
          </button>
          <button
            type="button"
            onClick={handleReset}
            className="shrink-0 rounded border px-3 py-2 text-sm"
            style={{ borderColor: CHROME.axisLine, color: CHROME.textMuted }}
          >
            Reset conversation
          </button>
        </div>
        <p className="mt-2 text-xs" style={{ color: CHROME.textMuted }}>
          Runs against the current filter panel state ({filterSummary}). Remembers the last {HISTORY_LIMIT} exchanges
          for follow-up questions.
        </p>
      </div>

      {history.length > 0 && (
        <div className="rounded-lg p-3 shadow-sm" style={{ backgroundColor: CHROME.surface, border: `1px solid ${CHROME.border}` }}>
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide" style={{ color: CHROME.textMuted }}>
            Recent conversation ({history.length}/{HISTORY_LIMIT})
          </h3>
          <div className="flex flex-col gap-1">
            {history.map((h, i) => (
              // eslint-disable-next-line react/no-array-index-key
              <p key={i} className="truncate text-xs" style={{ color: CHROME.textSecondary }}>
                <span className="font-medium" style={{ color: CHROME.textPrimary }}>
                  Q:
                </span>{" "}
                {h.question}
              </p>
            ))}
          </div>
        </div>
      )}

      {requestError && (
        <div
          className="rounded-lg p-4 text-sm shadow-sm"
          style={{ backgroundColor: CHROME.surface, border: `1px solid ${STATUS.critical}`, color: STATUS.critical }}
        >
          {requestError}
        </div>
      )}

      {response && (
        <div className="rounded-lg p-4 shadow-sm" style={{ backgroundColor: CHROME.surface, border: `1px solid ${CHROME.border}` }}>
          <p className="mb-3 text-sm font-semibold" style={{ color: CHROME.textPrimary }}>
            {response.question}
          </p>

          {!response.execution_success && (
            <p className="text-sm" style={{ color: STATUS.critical }}>
              {response.error ?? response.execution_error ?? "The query could not be executed."}
              {response.retried && " (a retry was attempted and also failed)"}
            </p>
          )}

          {response.execution_success && response.chart && response.chart.chart_type !== "none" && (
            <div className="mb-3">
              <AiResultChart
                chart={response.chart}
                onGraphDiv={(gd) => {
                  graphDivRef.current = gd;
                }}
              />
            </div>
          )}

          {response.formatted_answer && <MarkdownView markdown={response.formatted_answer} />}
          {!response.formatted_answer && response.formatting_error && (
            <p className="text-sm italic" style={{ color: CHROME.textMuted }}>
              Narrative unavailable: {response.formatting_error}
            </p>
          )}

          {response.execution_success && (
            <div className="mt-3 flex flex-wrap items-center gap-3 text-xs" style={{ color: CHROME.textMuted }}>
              <span>
                {response.elapsed_seconds.total?.toFixed(1)}s{response.retried ? " · retried once" : ""}
              </span>
              {response.formatted_answer && (
                <>
                  <button
                    type="button"
                    onClick={() => handleExport("pdf")}
                    disabled={exporting !== null}
                    className="rounded border px-2 py-1 disabled:opacity-50"
                    style={{ borderColor: CHROME.axisLine }}
                  >
                    {exporting === "pdf" ? "Exporting…" : "Export PDF"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleExport("docx")}
                    disabled={exporting !== null}
                    className="rounded border px-2 py-1 disabled:opacity-50"
                    style={{ borderColor: CHROME.axisLine }}
                  >
                    {exporting === "docx" ? "Exporting…" : "Export Word (.docx)"}
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {!response && !requestError && !loading && (
        <div
          className="flex min-h-[200px] flex-col items-center justify-center gap-2 rounded-lg p-8 text-center"
          style={{ backgroundColor: CHROME.surface, border: `1px dashed ${CHROME.axisLine}` }}
        >
          <p className="text-sm" style={{ color: CHROME.textMuted }}>
            Ask a question above to get a live answer with an auto-selected chart.
          </p>
        </div>
      )}
    </div>
  );
}
