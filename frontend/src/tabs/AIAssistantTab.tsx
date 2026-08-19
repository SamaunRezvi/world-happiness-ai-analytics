import { useEffect, useRef, useState } from "react";
import Plotly from "plotly.js-dist-min";
import { exportDocx, exportPdf, postAiQuery, postAiReset } from "../api/client";
import type { AiQueryResponse, ExportPayload } from "../api/types";
import { AiResultChart } from "../components/AiResultChart";
import { MarkdownView } from "../components/MarkdownView";
import { useAppContext } from "../state/AppContext";
import { CHROME, STATUS } from "../theme/colors";

interface HistoryTurn {
  question: string;
  answer: string;
}

const HISTORY_LIMIT = 5;

/** Natural-language analysis workspace with conversation memory, charts, and exports. */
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
        setHistory((current) => [...current, { question: q, answer: res.formatted_answer as string }].slice(-HISTORY_LIMIT));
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
      // Best-effort: local conversation state still resets if the request fails.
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

  const previousTurns = response ? history.slice(0, -1) : history;

  return (
    <div>
      <div className="page-head">
        <p className="page-eyebrow">AI Assistant</p>
        <h1 className="page-title">Ask the dataset</h1>
        <p className="page-sub">Answers use the active filters and remember the last {HISTORY_LIMIT} exchanges.</p>
      </div>

      <div className="flex flex-col gap-4">
        <section className="assistant-composer surface-card p-4 sm:p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <p className="text-[12.5px] text-[var(--text-secondary)]">Current scope: {filterSummary}</p>
            <button type="button" onClick={handleReset} className="quiet-button px-3 text-sm">
              Reset conversation
            </button>
          </div>

          <div className="flex flex-col gap-3 sm:flex-row">
            <input
              type="text"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") handleAsk();
              }}
              placeholder="Ask about trends, regions, countries, or relationships…"
              className="control min-h-12 flex-1 px-4 py-2.5 text-[15px]"
              disabled={loading}
            />
            <button
              type="button"
              onClick={handleAsk}
              disabled={loading || !question.trim()}
              className="primary-button min-h-12 shrink-0 px-6"
            >
              {loading ? `Working · ${(elapsedMs / 1000).toFixed(1)}s` : "Ask"}
            </button>
          </div>
          <p className="mt-3 text-[12.5px] leading-[1.4] text-[var(--text-secondary)]">
            Uses the active global filters and remembers the last {HISTORY_LIMIT} exchanges for follow-up questions.
          </p>
        </section>

        {previousTurns.length > 0 && (
          <section aria-label="Previous conversation" className="flex flex-col gap-4">
            <p className="px-1 text-[12.5px] font-semibold uppercase tracking-[0.07em] text-[var(--text-secondary)]">
              Previous exchanges · {previousTurns.length}/{HISTORY_LIMIT}
            </p>
            {previousTurns.map((turn, index) => (
              <div key={`${turn.question}-${index}`} className="flex flex-col gap-2.5">
                <div className="message-user px-4 py-2.5 text-[15px]">{turn.question}</div>
                <div className="message-assistant px-5 py-4">
                  <MarkdownView markdown={turn.answer} />
                </div>
              </div>
            ))}
          </section>
        )}

        {loading && (
          <div className="analysis-loading message-assistant flex items-center gap-4 px-5 py-4 text-[15px] text-[var(--text-secondary)]" aria-live="polite">
            <span className="analysis-orbit" aria-hidden="true"><span /></span>
            <div className="min-w-0 flex-1">
              <p className="font-medium text-[var(--text-primary)]">Analyzing the current view</p>
              <p className="text-[12.5px] text-[var(--text-secondary)]">Generating the query, result, and explanation · {(elapsedMs / 1000).toFixed(1)}s</p>
              <span className="analysis-progress mt-2" aria-hidden="true"><span /></span>
            </div>
          </div>
        )}

        {requestError && (
          <div className="surface-card border-red-200/80 bg-red-50/70 p-4 text-[15px]" style={{ color: STATUS.critical }}>
            {requestError}
          </div>
        )}

        {response && (
          <section className="flex flex-col gap-3" aria-label="Current answer">
            <div className="message-user px-4 py-2.5 text-[15px]">{response.question}</div>
            <div className="message-assistant message-assistant-active w-full max-w-none overflow-hidden p-5 sm:p-6">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-1.5">
                  <span className={`status-dot ${response.execution_success ? "good" : "critical"}`} aria-hidden="true" />
                  <span className="text-[12.5px] font-medium text-[var(--text-secondary)]">
                    {response.execution_success ? "Analysis complete" : "Analysis failed"} · {response.elapsed_seconds.total?.toFixed(1)}s
                    {response.retried ? " · retried once" : ""}
                  </span>
                </div>
                {response.execution_success && response.formatted_answer && (
                  <div className="flex flex-wrap gap-2">
                    <button type="button" onClick={() => handleExport("pdf")} disabled={exporting !== null} className="secondary-button px-3 py-1.5">
                      {exporting === "pdf" ? "Exporting…" : "Export PDF"}
                    </button>
                    <button type="button" onClick={() => handleExport("docx")} disabled={exporting !== null} className="secondary-button px-3 py-1.5">
                      {exporting === "docx" ? "Exporting…" : "Export Word"}
                    </button>
                  </div>
                )}
              </div>

              {!response.execution_success && (
                <p className="rounded-xl bg-red-50/70 px-4 py-3 text-[15px]" style={{ color: STATUS.critical }}>
                  {response.error ?? response.execution_error ?? "The query could not be executed."}
                  {response.retried && " (a retry was attempted and also failed)"}
                </p>
              )}

              {response.execution_success && response.chart && response.chart.chart_type !== "none" && (
                <div className="mb-5">
                  <AiResultChart
                    chart={response.chart}
                    onGraphDiv={(graphDiv) => {
                      graphDivRef.current = graphDiv;
                    }}
                  />
                </div>
              )}

              {response.formatted_answer && <MarkdownView markdown={response.formatted_answer} />}
              {!response.formatted_answer && response.formatting_error && (
                <p className="text-[15px] italic" style={{ color: CHROME.textSecondary }}>
                  Narrative unavailable: {response.formatting_error}
                </p>
              )}
            </div>
          </section>
        )}

        {!response && !requestError && !loading && (
          <div className="assistant-empty surface-card flex min-h-[260px] flex-col items-center justify-center gap-4 p-8 text-center">
            <span className="empty-orbit" aria-hidden="true">
              <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="1.6">
                <path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1" strokeLinecap="round" />
                <circle cx="12" cy="12" r="3.5" />
              </svg>
            </span>
            <div>
              <p className="text-[15px] font-medium text-[var(--text-primary)]">Your analysis will appear here</p>
              <p className="mt-1 text-sm text-[var(--text-secondary)]">Try asking for a regional comparison or a trend over time.</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
