<div align="center">

<img src="https://readme-typing-svg.demolab.com?font=Poppins&weight=600&size=28&duration=2800&pause=1200&color=2E86AB&center=true&vCenter=true&width=780&lines=AI-Powered+Analytics+Platform;for+the+World+Happiness+Report;Ask+a+question.+Get+a+live+chart." alt="AI-Powered Analytics Platform for the World Happiness Report" />

<p>
Ask plain-language questions about nine years of global wellbeing data and get
a live, LLM-generated chart back — backed by a real query engine, not a
canned demo.
</p>

<p>
<img src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
<img src="https://img.shields.io/badge/React-19-20232A?logo=react&logoColor=61DAFB" alt="React 19" />
<img src="https://img.shields.io/badge/Flask-3.0-000000?logo=flask&logoColor=white" alt="Flask 3.0" />
<img src="https://img.shields.io/badge/DuckDB-1.1-FFF000?logoColor=black" alt="DuckDB 1.1" />
<img src="https://img.shields.io/badge/License-All%20Rights%20Reserved-red" alt="License: All Rights Reserved" />
</p>

</div>

<br/>

<details>
<summary><strong>Table of contents</strong></summary>

- [What this is](#what-this-is)
- [Architecture](#architecture)
- [Features](#features)
- [Tech stack](#tech-stack)
- [Screenshots](#screenshots)
- [Setup](#setup)
  - [Prerequisites](#prerequisites)
  - [Quick start](#quick-start)
  - [Configuring the LLM provider](#configuring-the-llm-provider)
- [About the dataset](#about-the-dataset)
- [Deployment](#deployment)
- [License](#license)

</details>

## What this is

A full-stack analytics dashboard built on the **World Happiness Report
(2015–2023)** — 1,368 country-year records across happiness score, GDP per
capita, social support, life expectancy, freedom, generosity, and perceived
corruption.

Type a question in plain English — *"which region gained the most happiness
since 2015?"* — and the platform turns it into pandas code, runs that code
against the dataset in a locked-down sandbox, and renders the result as an
interactive chart with a short written explanation. Everything else in the
dashboard — the filters, the correlation heatmap, the choropleth map, the
comparative and anomaly-detection tools — runs on the same live query engine,
not pre-baked numbers.

The LLM layer is provider-agnostic: it runs against a local Ollama model for
development and against the Anthropic Claude API for production, switchable
with one environment variable.

## Architecture

```mermaid
flowchart LR
    csv[("World Happiness CSV\n2015 – 2023")] --> clean["Cleaning &\nvalidation pipeline"]
    clean --> duckdb[("DuckDB\nin-memory table")]
    duckdb --> api["Flask REST API"]

    api --> pipeline{"LLM pipeline\ncode gen → sandbox → narrative"}
    pipeline -->|LLM_PROVIDER=ollama| ollama["Ollama\nqwen2.5-coder"]
    pipeline -->|LLM_PROVIDER=anthropic| claude["Anthropic Claude API"]
    ollama --> pipeline
    claude --> pipeline

    api --> ui["React + TypeScript dashboard\nfilters · charts · export"]
```

Requests never touch the CSV directly — the cleaning pipeline runs once at
startup into an in-memory DuckDB table, and every API call after that is a
DuckDB/pandas query against that table, timed and logged.

## Features

**Explore the data**
- Global filter panel (year range, region, country) that drives every chart on the page at once
- Choropleth world map, correlation heatmap, distribution plots, dual-axis time series, scatter plot with regression line, and drill-down region/country bar charts
- A data-quality panel documenting exactly what's missing in the source data and how it was cleaned, instead of silently patching it

**Ask the dataset**
- Natural-language Q&A: type a question, get generated pandas code, a live-executed result, and a written explanation
- Understands domain synonyms — "wellbeing" → Happiness Score, "income" → GDP per Capita, "trust" → Corruption Perception — across a wide range of phrasings
- Generated code runs in a sandbox with no filesystem, network, or `os`/`sys` access
- One automatic retry if the generated code fails, with the error fed back to the model
- Remembers the last 5 exchanges, so follow-up questions ("what about just Western Europe?") carry context
- Three one-click preset analyses: Dataset Overview, Trend/Comparison Analysis, and Anomaly/Outlier Report

<details>
<summary><strong>Advanced analytics</strong></summary>

- **Comparative analysis** — put two regions, years, or country groups side by side across every wellbeing metric
- **Anomaly detection** — IQR/Z-score outlier scanning on any metric, year over year, with an AI-generated explanation for each flagged anomaly

</details>

**Report-ready output**
- AI picks a sensible chart type for each result (bar, line, scatter, table) with a one-sentence caption, and you can override it
- Export any result as PDF or Word (.docx) with the dataset metadata, applied filters, and narrative included, or export a single chart as PNG/SVG
- Light and dark themes, responsive from phone to 4K

## Tech stack

| Layer | Technology |
|---|---|
| **Backend** | Python, Flask, DuckDB, pandas, SciPy |
| **Frontend** | React, TypeScript, Vite, Tailwind CSS, Plotly.js |
| **LLM** | Provider-agnostic — Ollama (local) or Anthropic Claude API (cloud) |
| **Data layer** | DuckDB in-memory analytical engine over a cleaned, validated CSV |
| **Export** | ReportLab (PDF), python-docx (Word) |

## Screenshots

> Add the files below to `docs/screenshots/` in this repo to populate this
> section — these paths are referenced but the images aren't checked in yet.

| Overview — Light | Overview — Dark |
|---|---|
| `docs/screenshots/overview-light.png` | `docs/screenshots/overview-dark.png` |

| Exploration | AI Assistant |
|---|---|
| `docs/screenshots/exploration.png` | `docs/screenshots/ai-assistant.png` |

| Advanced Analytics |
|---|
| `docs/screenshots/advanced.png` |

## Setup

### Prerequisites

- **Python 3.10+**
- **Node.js 20.19+** (or 22.12+)
- **[Ollama](https://ollama.com)**, only if you're using the local LLM provider (default for development)

### Quick start

The backend and frontend are two separate long-running processes, so they
need two terminals.

**Terminal 1 — backend**

```bash
git clone https://github.com/SamaunRezvi/world-happiness-ai-analytics.git
cd world-happiness-ai-analytics/backend

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

pip install -r requirements.txt
cp .env.example .env           # defaults to LLM_PROVIDER=ollama, see below

python run.py                  # serves on http://127.0.0.1:5000
```

**Terminal 2 — frontend**

```bash
cd world-happiness-ai-analytics/frontend

npm install
npm run dev                    # serves on http://localhost:5173
```

Open `http://localhost:5173`. The dataset (`data/world_happiness_2015_2023.csv`)
loads automatically — there's nothing else to configure to get the dashboard
itself running end to end.

### Configuring the LLM provider

Set `LLM_PROVIDER` in `backend/.env` to switch between the two supported
backends:

**`ollama`** (default — local, free, no API key)

```bash
ollama pull qwen2.5-coder:7b
ollama serve
```

`OLLAMA_HOST` and `OLLAMA_MODEL` in `.env` let you point at a different host
or a larger model (`qwen2.5-coder:14b`) if you have the hardware for it.

**`anthropic`** (cloud, used in production)

```env
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
```

`ANTHROPIC_MODEL` defaults to a Haiku model, chosen deliberately for this
workload — the query-generation and narrative tasks here don't need a larger
model, and Haiku keeps per-query cost and latency low.

## About the dataset

The World Happiness Report source data spans nine survey years with
inconsistent schemas and decimal formats between them, normalized here into
one consistent table. This is documented rather than silently fixed:

- 28 rows are missing a `Region` value — small territories that weren't
  present in the source years that carried region data
- 1–2 rows have missing numeric values in individual metrics
- Life Expectancy, GDP per Capita, and Corruption Perception all needed
  per-year scale/direction normalization to line up across the nine source
  files — see the data-quality panel in the Overview tab for specifics

## Deployment

Not yet live. Once deployed:

- **Frontend** — Vercel
- **Backend API** — Render
- **LLM hosting** — Hugging Face Spaces

**Live demo:** [live demo link]

## License

All Rights Reserved — see [LICENSE](LICENSE). No part of this repository may
be copied, modified, distributed, or used without explicit written
permission from the copyright holder.
