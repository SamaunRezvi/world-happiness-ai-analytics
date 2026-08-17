"""Schema-aware prompt construction for the text-to-code pipeline (Task B1).

Prompt design rationale (for the report's Task B section):

1. **Real schema, not a hardcoded description.** ``build_code_generation_system_prompt``
   takes a live ``DatasetSchema`` (from ``data.loader.inspect_schema``) and
   renders column names, dtypes, null rates, and sample values directly
   from the actual cleaned dataset. If the dataset or cleaning pipeline
   changes, the prompt updates automatically -- there is no separate copy
   of the schema to keep in sync, and it can never drift out of date with
   what the sandbox is actually executing against.
2. **Explicit synonym mapping.** Informal question phrasing ("wellbeing",
   "income", "trust") doesn't literally match the dataset's column names.
   A dedicated synonym section resolves this instead of hoping the LLM
   infers it, and is the mechanism Task B1 is graded on (10+ varied
   phrasings resolving to the correct column).
3. **Few-shot examples use the real column names**, including the
   space-containing ones (``df["Happiness Score"]``, not dot access) --
   this is the single most common mistake a code-generation LLM makes
   against this schema, so it's shown directly rather than described.
4. **Single-contract output**: the model must assign its answer to a
   variable named ``result``. This keeps the sandbox's job simple (run the
   code, read one variable) instead of parsing a bare expression or
   guessing which of several statements is "the answer" -- and it lets
   multi-line code (groupby -> sort -> select) work as naturally as a
   one-liner.
5. **No markdown fences, no prose** in the code-generation response --
   explicit instruction plus a stripping step in ``pipeline.py`` as a
   defensive fallback, since LLMs (especially smaller local models) don't
   always follow formatting instructions perfectly.
"""

from __future__ import annotations

from data.schema import DatasetSchema

# Informal phrasing -> actual column name. Covers the mappings CLAUDE.md
# names explicitly (wellbeing/income/trust) plus the natural extensions
# needed for B1's "10+ varied phrasings" requirement. Life Expectancy gets
# an extra note since it's a normalized index, not literal years (see
# cleaning.py) -- an LLM given only the column name would reasonably guess
# it stores ages, so the mapping and unit are stated together.
SYNONYM_MAP: dict[str, str] = {
    "wellbeing": "Happiness Score",
    "well-being": "Happiness Score",
    "happiness": "Happiness Score",
    "satisfaction": "Happiness Score",
    "life satisfaction": "Happiness Score",
    "income": "GDP per Capita",
    "wealth": "GDP per Capita",
    "prosperity": "GDP per Capita",
    "economic output": "GDP per Capita",
    "trust": "Corruption Perception",
    "honesty": "Corruption Perception",
    "government trust": "Corruption Perception",
    "corruption": "Corruption Perception",
    "support": "Social Support",
    "community": "Social Support",
    "social network": "Social Support",
    "longevity": "Life Expectancy (normalized index, NOT literal years -- see column note)",
    "life span": "Life Expectancy (normalized index, NOT literal years -- see column note)",
    "generosity": "Generosity",
    "charity": "Generosity",
    "giving": "Generosity",
    "freedom": "Freedom",
    "liberty": "Freedom",
    "autonomy": "Freedom",
}

# (question, code) pairs using the dataset's real column names, including
# the space-containing ones that require bracket access. Deliberately
# spans: simple filter+aggregate, top-N, multi-metric groupby, a time
# series for one country, a two-group comparison, and a correlation --
# the shapes B2/B3/C2 need code for.
FEW_SHOT_EXAMPLES: list[tuple[str, str]] = [
    (
        "What is the average happiness score in Western Europe?",
        'result = df[df["Region"] == "Western Europe"]["Happiness Score"].mean()',
    ),
    (
        "Which 5 countries had the highest wellbeing in 2023?",
        'result = df[df["Year"] == 2023].nlargest(5, "Happiness Score")[["Country", "Happiness Score"]]',
    ),
    (
        "Show the average income and trust by region.",
        'result = df.groupby("Region")[["GDP per Capita", "Corruption Perception"]].mean().reset_index()',
    ),
    (
        "How has Finland's happiness score changed from 2015 to 2023?",
        'result = df[df["Country"] == "Finland"].sort_values("Year")[["Year", "Happiness Score"]]',
    ),
    (
        "Compare average social support between North America and ANZ and South Asia.",
        'result = df[df["Region"].isin(["North America and ANZ", "South Asia"])].groupby("Region")["Social Support"].mean().reset_index()',
    ),
    (
        "What is the correlation between GDP per capita and happiness score?",
        'result = df["GDP per Capita"].corr(df["Happiness Score"])',
    ),
]


def _format_schema_section(schema: DatasetSchema) -> str:
    """Render a DatasetSchema into a compact column-by-column reference block."""
    lines = [f"Table: {schema.table_name} ({schema.row_count} rows, {schema.column_count} columns)", ""]
    for col in schema.columns:
        parts = [f'- `{col.name}` ({col.dtype})']
        if col.null_count:
            parts.append(f"{col.null_count} nulls ({col.null_percentage}%)")
        if col.min_value is not None and col.max_value is not None:
            parts.append(f"range [{col.min_value}, {col.max_value}]")
        else:
            parts.append(f"{col.unique_count} unique values")
        if col.sample_values:
            parts.append(f"e.g. {col.sample_values[:4]}")
        line = ", ".join(parts)
        if col.note:
            line += f"\n  NOTE: {col.note}"
        lines.append(line)
    return "\n".join(lines)


def _format_synonym_section() -> str:
    """Render the synonym map as a bullet list for the prompt."""
    lines = [f'- "{term}" -> `{column}`' for term, column in SYNONYM_MAP.items()]
    return "\n".join(lines)


def _format_few_shot_section() -> str:
    """Render the few-shot examples as question/code pairs."""
    blocks = []
    for question, code in FEW_SHOT_EXAMPLES:
        blocks.append(f"Q: {question}\n{code}")
    return "\n\n".join(blocks)


def build_code_generation_system_prompt(schema: DatasetSchema) -> str:
    """Build the schema-aware system prompt for pandas code generation.

    Used for both the initial code-generation call and the single
    auto-retry (Task B2) -- the retry reuses this same system prompt with
    a different user message that includes the failed code and error.

    Args:
        schema: Live schema from ``data.loader.inspect_schema``, injected
            directly so the prompt can never drift from the actual
            (cleaned) dataset it will execute against.

    Returns:
        The system prompt string.
    """
    return f"""You are a data analyst assistant. You write pandas code to answer \
questions about a World Happiness Report dataset (2015-2023).

The dataset is available as a pandas DataFrame called `df`. Its schema:

{_format_schema_section(schema)}

Column names contain spaces -- always use bracket access, e.g. \
df["Happiness Score"], never df.Happiness Score.

Users often phrase questions informally. Resolve these terms to the real \
column names:

{_format_synonym_section()}

Examples of questions and the pandas code that answers them:

{_format_few_shot_section()}

Rules:
1. Write Python code using only the `df` DataFrame and the `pd` (pandas) module.
2. Assign your final answer to a variable named `result`.
3. Return ONLY the code. No explanation, no markdown code fences (no ```), \
no comments, no print statements.
4. Do not import anything, read/write files, or access the network.
5. If the question references a synonym above, use the mapped column name.
"""


def build_retry_user_message(question: str, failed_code: str, error: str) -> str:
    """Build the user message for the single auto-retry after execution fails.

    Reuses the same system prompt as the original generation call --
    only the user turn changes, now including the failed code and the
    sandbox's error so the model can correct it.

    Args:
        question: The original natural-language question.
        failed_code: The code that failed to execute.
        error: The error message returned by the sandbox.

    Returns:
        The retry user-message string.
    """
    return f"""The following code failed to execute. Fix it and return only \
the corrected code (same rules as before: only `df`/`pd`, assign to \
`result`, no fences, no explanation).

Question: {question}

Code that failed:
{failed_code}

Error:
{error}
"""


def format_history_context(history: list[tuple[str, str]] | None) -> str:
    """Render recent Q&A history as a prompt-prefix block (Task B4).

    Prepended to both the initial code-generation question and the retry
    message so a follow-up like "what about just for 2023?" can be
    resolved against the prior question's implied filter (e.g. a region)
    even if the retry path is hit.

    Args:
        history: Recent (question, answer) pairs from ``ConversationMemory
            .get_history()``, oldest first. ``None`` or empty -> no block.

    Returns:
        The context block (ending in a separator), or ``""`` if there is
        no history to include.
    """
    if not history:
        return ""
    turns = "\n\n".join(f"Q: {question}\nA: {answer}" for question, answer in history)
    return f"""Recent conversation history (use this to resolve references like \
"that region", "what about...", or a filter implied by a previous question -- \
but if the current question stands on its own, answer it directly):

{turns}

---

"""


def build_formatting_system_prompt() -> str:
    """Build the system prompt for Phase 3 (Markdown result formatting)."""
    return """You are a data analyst writing a short answer for a non-technical \
reader. You will be given a question, the pandas code that was run, and its \
result. Write a brief Markdown-formatted answer:

- Directly answer the question first.
- Add 1-3 sentences of brief analysis or context if it's genuinely useful.
- Use a Markdown table only if the result is tabular with more than one row.
- Do not mention pandas, code, or "the DataFrame" -- write for someone who \
only sees the answer, not the mechanics.
- Be concise. No headers, no preamble like "Based on the data...".
- The dataset is a country-year panel: each country appears in up to 9 rows \
(one per year, 2015-2023), so a row count is not the same as a count of \
distinct countries. Check the code: if it counts rows (e.g. `.shape[0]`, \
`len(...)`, a plain `.count()`) rather than distinct values (e.g. \
`.nunique()` on `Country`), describe that number as "country-year \
observations" or "records", not "countries" -- do not say "N countries" \
unless the code actually counted distinct countries or the result is \
naturally one row per country (e.g. a single year's top-N list).
- "GDP per Capita" is the natural log of real GDP per capita (WHR's \
"Logged GDP per capita" variable), NOT raw dollars -- typical values run \
roughly 6-12. Never prefix it with "$" or format it as currency (e.g. \
never write "$9,449.80") -- present it as a plain decimal number (e.g. \
"9.45"), and don't mistake a value in this range for a literal dollar \
figure.
"""


def build_formatting_user_message(question: str, code: str, result_repr: str) -> str:
    """Build the user message for Phase 3 (Markdown result formatting).

    Args:
        question: The original natural-language question.
        code: The pandas code that produced the result.
        result_repr: A string representation of the executed result.

    Returns:
        The formatting user-message string.
    """
    return f"""Question: {question}

Code executed:
{code}

Result:
{result_repr}
"""


def build_chart_caption_system_prompt() -> str:
    """Build the system prompt for the one-sentence AI chart caption (Task C3).

    A separate, much smaller call than Phase 3 formatting: the narrative
    answer explains the *result* in prose for a reader who may not even
    look at the chart, while this caption describes what the *chart*
    specifically shows (its axes/series) for a reader looking at it.
    """
    return """You write a single, short caption for a chart in a data \
dashboard. Given the question that was asked, the chart type, and a preview \
of the charted data, write ONE sentence (max ~20 words) describing what the \
chart shows. No preamble, no quotes, no markdown -- just the sentence."""


def build_chart_caption_user_message(question: str, chart_type: str, data_preview: str) -> str:
    """Build the user message for the chart caption call (Task C3).

    Args:
        question: The original natural-language question.
        chart_type: The auto-selected chart type (e.g. "bar", "line").
        data_preview: A short text preview of the charted data.

    Returns:
        The caption user-message string.
    """
    return f"""Question: {question}
Chart type: {chart_type}
Data preview:
{data_preview}
"""
