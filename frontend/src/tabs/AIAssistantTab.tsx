import { CHROME } from "../theme/colors";

/**
 * Placeholder for Task C3/B integration: the natural-language query
 * interface wired to the backend's LLM pipeline (backend/llm/pipeline.py,
 * already built in Task B2/B4/B5). Deliberately not implemented yet --
 * scoped out of this turn (C1/C2 only) by explicit instruction.
 */
export function AIAssistantTab() {
  return (
    <div
      className="flex min-h-[400px] flex-col items-center justify-center gap-2 rounded-lg p-8 text-center shadow-sm"
      style={{ backgroundColor: CHROME.surface, border: `1px dashed ${CHROME.axisLine}` }}
    >
      <h2 className="text-base font-semibold" style={{ color: CHROME.textPrimary }}>
        AI Assistant — coming in Task C3
      </h2>
      <p className="max-w-md text-sm" style={{ color: CHROME.textMuted }}>
        This tab will host the natural-language query interface, wired to the
        backend&apos;s LLM pipeline (schema-aware prompting, sandboxed pandas
        execution, conversation memory, and AI-selected chart rendering).
      </p>
    </div>
  );
}
