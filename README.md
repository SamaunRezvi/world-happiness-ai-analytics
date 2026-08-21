<div align="center">

![World Happiness Analytics banner](https://capsule-render.vercel.app/api?type=waving&color=0:0071E3,50:5856D6,100:0A84FF&height=220&section=header&text=World%20Happiness%20Analytics&fontSize=42&fontColor=ffffff&fontAlignY=35&animation=fadeIn&desc=Explore%20the%20data.%20Ask%20better%20questions.%20Discover%20what%20drives%20happiness.&descAlignY=57&descSize=16)

<a href="https://world-happiness-ai-analytics.vercel.app/">
  <img src="https://readme-typing-svg.demolab.com?font=Inter&weight=600&size=20&pause=1200&color=0A84FF&center=true&vCenter=true&width=700&lines=Explore+9+years+of+global+happiness+data;Ask+questions+in+plain+English;Turn+real+data+into+interactive+insights" alt="Animated overview of the platform" />
</a>

<p>
Ask plain-language questions about nine years of global wellbeing data and get
a live, LLM-generated chart back, backed by a real query engine, not a canned
demo.
</p>

<p>
<a href="https://world-happiness-ai-analytics.vercel.app/"><img src="https://img.shields.io/badge/Launch_Live_Demo-0071E3?style=for-the-badge&logo=vercel&logoColor=white" alt="Launch live demo" /></a>
<a href="https://github.com/SamaunRezvi/world-happiness-ai-analytics"><img src="https://img.shields.io/badge/View_Source-181717?style=for-the-badge&logo=github&logoColor=white" alt="View source" /></a>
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

- [Live demo](#live-demo)
- [What this is](#what-this-is)
- [Architecture](#architecture)
- [Features](#features)
- [Tech stack](#tech-stack)
- [Screenshots](#screenshots)
- [Setup](#setup)
  - [Prerequisites](#prerequisites)
  - [Quick start](#quick-start)
  - [LLM configuration](#llm-configuration)
- [About the dataset](#about-the-dataset)
- [Deployment](#deployment)
- [License](#license)

</details>

## Live demo

The dashboard is live and ready to explore:

<div align="center">

### [Open World Happiness Analytics](https://world-happiness-ai-analytics.vercel.app/)

[![Live on Vercel](https://img.shields.io/badge/LIVE_ON_VERCEL-Visit_Dashboard-00C7B7?style=for-the-badge&logo=vercel&logoColor=white)](https://world-happiness-ai-analytics.vercel.app/)

</div>

## What this is

A full-stack analytics dashboard built on the **World Happiness Report
(2015-2023)**, with 1,368 country-year records across happiness score, GDP
per capita, social support, life expectancy, freedom, generosity, and
perceived corruption.

Type a question in plain English, such as *"which region gained the most
happiness since 2015?"*, and the platform turns it into pandas code, runs
that code against the dataset in a locked-down sandbox, and renders the
result as an interactive chart with a short written explanation. Everything
else in the dashboard, including the filters, the correlation heatmap, the
choropleth map, and the comparative and anomaly-detection tools, runs on the
same live query engine, not pre-baked numbers.

The LLM layer runs against a local Ollama model, so the whole platform,
including the natural-language assistant, works fully offline with no API
key required.

## Architecture

```mermaid
flowchart LR
    csv[("World Happiness CSV\n2015-2023")] --> clean["Cleaning &\nvalidation pipeline"]
    clean --> duckdb[("DuckDB\nin-memory table")]
    duckdb --> api["Flask REST API"]

    api --> pipeline["LLM pipeline\ncode gen -> sandbox -> narrative"]
    pipeline --> ollama["Ollama\nqwen2.5-coder"]
    ollama --> pipeline

    api --> ui["React + TypeScript dashboard\nfilters, charts, export"]
```

Requests never touch the CSV directly. The cleaning pipeline runs once at
startup into an in-memory DuckDB table, and every API call after that is a
DuckDB/pandas query against that table, timed and logged.

## Features

**Explore the data**
- Global filter panel (year range, region, country) that drives every chart on the page at once
- Choropleth world map, correlation heatmap, distribution plots, dual-axis time series, scatter plot with regression line, and drill-down region/country bar charts
- A data-quality panel documenting exactly what's missing in the source data and how it was cleaned, instead of silently patching it

**Ask the dataset**
- Natural-language Q&A: type a question, get generated pandas code, a live-executed result, and a written explanation
- Understands domain synonyms such as "wellbeing" → Happiness Score, "income" → GDP per Capita, and "trust" → Corruption Perception, across a wide range of phrasings
- Generated code runs in a sandbox with no filesystem, network, or `os`/`sys` access
- One automatic retry if the generated code fails, with the error fed back to the model
- Remembers the last 5 exchanges, so follow-up questions ("what about just Western Europe?") carry context
- Three one-click preset analyses: Dataset Overview, Trend/Comparison Analysis, and Anomaly/Outlier Report

<details>
<summary><strong>Advanced analytics</strong></summary>

- **Comparative analysis**: put two regions, years, or country groups side by side across every wellbeing metric
- **Anomaly detection**: IQR/Z-score outlier scanning on any metric, year over year, with an AI-generated explanation for each flagged anomaly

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
| **LLM** | Ollama, running locally |
| **Data layer** | DuckDB in-memory analytical engine over a cleaned, validated CSV |
| **Export** | ReportLab (PDF), python-docx (Word) |

## Screenshots

| Overview (Light) | Overview (Dark) |
|---|---|
| ![Overview, light theme](assets/overview-light.png) | ![Overview, dark theme](assets/overview-dark.png) |

| Exploration | AI Assistant |
|---|---|
| ![Exploration tab](assets/exploration.png) | ![AI Assistant tab](assets/ai-assistant.png) |

| Advanced Analytics |
|---|
| ![Advanced analytics tab](assets/advanced.png) |

## Setup

### Prerequisites

- **Python 3.10+**
- **Node.js 20.19+** (or 22.12+)
- **[Ollama](https://ollama.com)**, installed and running locally

### Quick start

The backend and frontend are two separate long-running processes, so they
need two terminals.

**Terminal 1: backend**

```bash
git clone https://github.com/SamaunRezvi/world-happiness-ai-analytics.git
cd world-happiness-ai-analytics/backend

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

pip install -r requirements.txt
cp .env.example .env           # LLM_PROVIDER=ollama by default, see below

python run.py                  # serves on http://127.0.0.1:5000
```

**Terminal 2: frontend**

```bash
cd world-happiness-ai-analytics/frontend

npm install
npm run dev                    # serves on http://localhost:5173
```

Open `http://localhost:5173`. The dataset
(`data/world_happiness_2015_2023.csv`) loads automatically, so there's
nothing else to configure to get the dashboard itself running end to end.

### LLM configuration

The AI Assistant runs entirely on a local Ollama model. Pull the model once
and make sure the Ollama server is running before you start the backend:

```bash
ollama pull qwen2.5-coder:7b
ollama serve
```

`backend/.env` (copied from `.env.example`) already has `LLM_PROVIDER=ollama`
set by default. `OLLAMA_HOST` and `OLLAMA_MODEL` in that same file let you
point at a different host, or a larger model (`qwen2.5-coder:14b`) if you
have the hardware for it. No account, sign-up, or API key is needed anywhere
in this setup.

## About the dataset

The World Happiness Report source data spans nine survey years with
inconsistent schemas and decimal formats between them, normalized here into
one consistent table. This is documented rather than silently fixed:

- 28 rows are missing a `Region` value: small territories that weren't
  present in the source years that carried region data
- 1-2 rows have missing numeric values in individual metrics
- Life Expectancy, GDP per Capita, and Corruption Perception all needed
  per-year scale/direction normalization to line up across the nine source
  files. See the data-quality panel in the Overview tab for specifics.

## Deployment

The production dashboard is available at
**[world-happiness-ai-analytics.vercel.app](https://world-happiness-ai-analytics.vercel.app/)**.

Deployment configuration for the platform is included in the repository:

- **Frontend**: Vercel, root directory `frontend/` (`frontend/vercel.json`)
- **Backend API**: Render (`render.yaml`)
- **LLM hosting**: Hugging Face Spaces, Docker SDK (`ollama-space/`)

## License

All Rights Reserved. See [LICENSE](LICENSE) for the full text. No part of
this repository may be copied, modified, distributed, or used without
explicit written permission from the copyright holder.

<div align="center">

![Animated footer](https://capsule-render.vercel.app/api?type=waving&color=0:0A84FF,50:5856D6,100:0071E3&height=110&section=footer&animation=fadeIn)

</div>
