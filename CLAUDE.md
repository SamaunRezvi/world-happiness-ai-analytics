# CLAUDE.md

Project context and standing rules for Claude Code. Read this fully before writing any code.

## Project

AI-Powered Data Analytics & Visualization Platform - Capstone Project (Deep Learning course, Masters in CSE).
Total 13 marks (Project Work 8 + Presentation 5). Solo team.

Dataset: **World Happiness Report (2015-2023)**
- File: `data/world_happiness_2015_2023.csv`
- 1,368 rows, 9 years, 10 columns
- Columns: `Country, Region, Year, Happiness Score, GDP per Capita, Social Support, Life Expectancy, Freedom, Generosity, Corruption Perception`
- Known data quality issues (document these, don't silently fix): 28 rows have missing `Region` (small territories not present in source years that had region data), 1-2 rows have missing numeric values, source years had inconsistent schemas/decimal formats that were normalized during preparation.

Goal: build a working end-to-end platform where a user asks natural-language questions about the dataset, gets LLM-generated pandas code executed live, sees auto-generated interactive visualizations, and can export results as PDF/Word.

## Stack

- **Backend:** Python 3.10+, Flask, DuckDB (or pandas where simpler) for the data layer
- **Frontend:** React + TypeScript + Tailwind CSS
- **Visualization:** Plotly.js (or Recharts) on frontend
- **LLM layer:** Provider-agnostic abstraction, switchable via `.env` (`LLM_PROVIDER=ollama` or `LLM_PROVIDER=anthropic`)
  - Local dev/testing: Ollama, model `qwen2.5-coder:7b` or `qwen2.5-coder:14b` (NOT llama3.1:8b - use a code-specialized model)
  - Final/cloud: Anthropic Claude API (Haiku model - cheap, sufficient for this task)
- **Version control:** Git, regular meaningful commits (single-commit repos are explicitly penalized by the rubric)

## Standing Rules (non-negotiable)

1. **No AI attribution anywhere** - not in code comments, not in UI text, not in README, not in the written report's visible content. This is a personal/product-quality standard, not just an assignment rule.
2. **No hardcoded data or fake results.** All content must be data-driven from the actual dataset and live LLM calls. Never stub/fake an LLM response and ship it as real.
3. **No `git push` without explicit human approval** - Claude Code can stage/commit locally but push is human-only.
4. **`.env` for all secrets** (API keys). Never commit `.env`. Add it to `.gitignore` immediately in step 1.
5. **Vertical-slice development** - get one full flow working end-to-end (load data -> one query -> one LLM call -> one chart rendered) before expanding breadth. Don't build all of Task A fully before touching B/C.
6. **Production-grade code quality** - docstrings on all modules/functions, type hints, proper error handling. This is being built as a real final project, not a demo/prototype.
7. **Sandbox security is critical** - the LLM-generated code execution sandbox (Task B2) must block imports, file access, `os`/`sys` modules, and all network calls. Document the security rationale explicitly in code comments and later in the report.

## Task Breakdown & Marks (reference: full assignment PDF has complete detail)

**Task A - Data Layer & Backend (2.0 marks)**
- A1 Data ingestion + schema inspection module (column names, dtypes, unique counts, null counts, sample values -> structured JSON/dataclass for LLM context)
- A2 Query engine: direct aggregation (groupby, multi-metric) + filtered query (categorical/range filters then aggregate); return pandas DataFrames with execution time logged
- A3 Data quality/profiling: missing %, duplicates, outlier counts (IQR), plus at least 2 real cleaning steps; show a data quality summary card in UI
- A4 Performance: filtered aggregation under 500ms; document storage format trade-offs in report

**Task B - LLM Integration & NL Query Engine (2.5 marks)**
- B1 Schema-aware system prompt with column descriptions, sample values, synonym mapping (e.g. "revenue"->"Happiness Score" type mappings for this dataset - think "wellbeing"->"Happiness Score", "income"->"GDP per Capita", "trust"->"Corruption Perception"); demonstrate correct column ID across 10+ varied phrasings
- B2 3-phase pipeline: Code Generation (LLM) -> Sandboxed Execution -> Result Formatting (LLM, Markdown output). Single auto-retry on execution failure (send error back to LLM)
- B3 3+ preset analytical prompts: Dataset Overview, Trend/Comparison Analysis, Anomaly/Outlier Report - LLM narrative rendered as Markdown
- B4 Conversation memory: last 5 interactions, session reset button, demonstrable follow-up context awareness
- B5 Response validation (empty/truncated/timeout handling), loading indicator with elapsed time, 5-question benchmark table in report

**Task C - Visualization & Dashboard UI (2.0 marks)**
- C1 3+ tabs (Overview / Exploration / AI Assistant), global filter panel affecting all views, persistent session state, responsive at 1280px+
- C2 6+ chart types from: time series (dual axis), geographic map (choropleth - good fit, this dataset has Country/Region), correlation heatmap, distribution plot, sankey/sunburst, animated/slider chart, scatter+regression, grouped/stacked bar. Consistent color scheme, axis labels, tooltips, titles on all.
- C3 AI-driven chart auto-selection based on result shape (bar/line/scatter/table), user override option, one-sentence LLM-generated caption per AI chart
- C4 Export: PDF (AI response), Word (.docx) with styled tables/headings, PNG/SVG per chart. Exported report must include dataset metadata, applied filters, AI narrative, chart images.

**Task D - Advanced Features (1.5 marks) - pick exactly 2**
- Recommended for this dataset: **Comparative Analysis** (compare regions/years/country groups, e.g. Nordic vs South Asia) + **Anomaly Detection** (IQR/Z-score on happiness score year-over-year, LLM explains flagged anomalies)
- Alternative worth considering: Predictive Analytics (regress Happiness Score on GDP/Social Support/etc, LLM explains feature importance)

## Build Order (solo pace)

1. Data loader (`data/loader.py`) + schema extraction -> get real schema JSON out
2. Minimal Flask API with one aggregation endpoint
3. Ollama connection test: one hardcoded question -> generated code -> executed result (core B1+B2 loop, no UI yet)
4. React shell + one chart rendering that one result end-to-end
5. Once the full spine works, expand: more query types, more chart types, memory, insights, export, Task D features
6. Data quality profiling and performance benchmarking (A3/A4) can be done in parallel with step 1 since it's independent

## Report Requirements (keep in mind while building - collect evidence as you go)

Max 20 pages PDF. Needs: architecture diagram, schema docs, prompt design rationale with question->column mapping examples, 10-question benchmark accuracy table, screenshot of every chart type, honest limitations section (this is a good place to discuss local-vs-API LLM tradeoffs if using Ollama for dev), future work, references.

Take screenshots and save benchmark results AS YOU BUILD, not at the end.
