"""Manual verification script for Task B3 (insights), B4 (memory), B5 (reliability).

Runs against the real cleaned dataset and whichever provider is
configured via LLM_PROVIDER in backend/.env.

Sections:
    1. B3 -- runs all 3 preset analytical insights and prints the full
       Markdown output (deterministic table + LLM narrative) for each.
    2. B4 -- demonstrates conversation memory: asks a question, adds it to
       memory, asks a follow-up that only makes sense with that context,
       prints both full exchanges to show the follow-up resolved
       correctly, then demonstrates reset() clearing the context.
    3. B5 -- demonstrates graceful handling of empty/truncated/provider-
       error responses using controlled fake providers (labeled as such,
       not presented as real model output), then runs a 5-question subset
       of the Task B1/B2 benchmark with real timing and prints a
       report-ready Markdown quality table that the author (not the LLM)
       fills in by inspecting the real output -- includes the row-vs-
       country nuance found earlier as a real completeness/format issue.

Usage (from backend/):
    python -m tests.verify_task_b
"""

from __future__ import annotations

import logging

from data.loader import load_dataset
from llm import insights
from llm.memory import ConversationMemory
from llm.pipeline import run_pipeline
from llm.provider import LLMProvider, LLMProviderError, LLMResponse, get_provider

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")


def section(title: str) -> None:
    """Print a section banner."""
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def run_b3(connection, provider) -> None:
    """B3: run all 3 preset analytical insights and print full Markdown output."""
    section("TASK B3 -- PRESET ANALYTICAL INSIGHTS")

    for fn in (insights.dataset_overview, insights.trend_comparison_analysis, insights.anomaly_outlier_report):
        result = fn(connection, provider)
        print("\n" + "-" * 80)
        print(result.markdown)
        print(f"\n(generated in {result.elapsed_seconds:.2f}s)")


def run_b4(connection, provider) -> None:
    """B4: demonstrate conversation memory and context-aware follow-ups."""
    section("TASK B4 -- CONVERSATION MEMORY / CONTEXT AWARENESS")

    memory = ConversationMemory(max_history=5)

    q1 = "What is the average happiness score in South Asia?"
    print(f"\nQ1 (no prior context): {q1}")
    r1 = run_pipeline(q1, provider, connection, memory=memory)
    print(f"Code: {r1.code}")
    print(f"Result: {r1.sandbox_result.result}")
    print(f"Answer: {r1.formatted_answer}")
    memory.add(q1, r1.formatted_answer or "")

    q2 = "What about just for 2023?"
    print(f"\nQ2 (follow-up, only makes sense with Q1's context): {q2}")
    r2 = run_pipeline(q2, provider, connection, memory=memory)
    print(f"Code: {r2.code}")
    print(f"Result: {r2.sandbox_result.result}")
    print(f"Answer: {r2.formatted_answer}")

    used_context = "South Asia" in r2.code or '"Region"' in r2.code
    print(f"\n-> Q2's generated code references Region/South Asia (context resolved correctly): {used_context}")
    memory.add(q2, r2.formatted_answer or "")

    print(f"\nMemory size before reset: {len(memory)}")
    memory.reset()
    print(f"Memory size after reset: {len(memory)}")

    q3 = "What about just for 2023?"
    print(f"\nQ3 (same follow-up phrasing, but AFTER reset -- no context available): {q3}")
    r3 = run_pipeline(q3, provider, connection, memory=memory)
    print(f"Code: {r3.code}")
    print(f"Result: {r3.sandbox_result.result if r3.sandbox_result.success else r3.error}")
    print("-> Without memory, the same phrasing has no region to resolve against -- "
          "demonstrates the follow-up depended on stored context, not the question alone.")


def run_b5_error_handling_demo(connection) -> None:
    """B5 part 1: demonstrate graceful handling of failure modes via controlled fakes.

    These use deliberately-controlled fake providers to exercise failure
    paths that are impractical to reliably trigger from a real model on
    demand (empty/truncated output, a dead connection). They are labeled
    as demonstrations of the error-handling machinery, not presented as
    real LLM benchmark output.
    """
    section("TASK B5 -- GRACEFUL FAILURE HANDLING (controlled demonstration, not real LLM output)")

    class EmptyProvider(LLMProvider):
        model = "demo-empty"

        def generate(self, prompt, system=None, max_tokens=1024):
            return LLMResponse(text="", truncated=False, elapsed_seconds=0.01)

    class TruncatedProvider(LLMProvider):
        model = "demo-truncated"

        def generate(self, prompt, system=None, max_tokens=1024):
            return LLMResponse(text='result = df["Happiness Sc', truncated=True, elapsed_seconds=0.01)

    class UnreachableProvider(LLMProvider):
        model = "demo-unreachable"

        def generate(self, prompt, system=None, max_tokens=1024):
            raise LLMProviderError("Cannot connect to Ollama at http://localhost:11434. Is Ollama running?")

    for label, fake_provider in [
        ("Empty LLM response", EmptyProvider()),
        ("Truncated LLM response", TruncatedProvider()),
        ("Unreachable provider (connection/timeout)", UnreachableProvider()),
    ]:
        outcome = run_pipeline("does not matter for this demo", fake_provider, connection)
        print(f"\n{label}:")
        print(f"  Crashed: No")
        print(f"  error field: {outcome.error!r}")
        print(f"  execution_success: {outcome.sandbox_result.success}")


BENCHMARK_QUESTIONS = [
    "What is the average happiness score in Western Europe?",
    "How many countries are in the Sub-Saharan Africa region?",
    "How has Japan's happiness score changed from 2015 to 2023?",
    "Show me the top 10 countries by wellbeing in 2023.",
    "Compare average income between Western Europe and South Asia.",
]


def run_b5_benchmark(connection, provider) -> None:
    """B5 part 2: run 5 benchmark questions with real timing, print raw results.

    The quality table itself (accuracy/completeness/format compliance) is
    filled in separately after inspecting this real output -- see the
    ratings printed at the end, which are the author's assessment of the
    actual results below, not LLM self-grading.
    """
    section("TASK B5 -- 5-QUESTION BENCHMARK (real provider, real timing)")

    for i, question in enumerate(BENCHMARK_QUESTIONS, start=1):
        outcome = run_pipeline(question, provider, connection)
        print(f"\n[{i}/5] {question}")
        print(f"  Code: {outcome.code}")
        if outcome.sandbox_result.success:
            print(f"  Result: {outcome.sandbox_result.result}")
        else:
            print(f"  EXECUTION FAILED: {outcome.error}")
        print(f"  Answer: {outcome.formatted_answer}")
        print(f"  Retried: {outcome.retried} | Elapsed: {outcome.elapsed_seconds.get('total', 0):.2f}s")


# Author's assessment from TWO consecutive real runs of this exact
# benchmark against qwen2.5-coder:7b, same questions, same prompts --
# not LLM self-grading. Code generation and sandbox execution were 5/5
# correct in both runs (0 retries needed); every issue below is in the
# LLM's natural-language narrative. The two runs produced *different*
# narrative quality for 3 of 5 questions (Q2, Q4, Q5) despite identical
# input -- documented explicitly as a finding, not smoothed over, since
# it's the most important thing this benchmark surfaced: with a small
# local model, a single run is not representative, and prompt fixes that
# work once (see Q2) are not guaranteed to hold on the next call.
B5_QUALITY_RATINGS = [
    {
        "question": "Avg happiness score, Western Europe",
        "accuracy": "Pass",
        "completeness": "Pass",
        "format": "Pass",
        "notes": "Clean in both runs: correct filter+mean, concise prose, no issues.",
    },
    {
        "question": "How many countries in Sub-Saharan Africa?",
        "accuracy": "Pass",
        "completeness": "Run-dependent",
        "format": "Run-dependent",
        "notes": (
            'Code correctly counts rows (328) in both runs. Run 1: answer said "328 '
            'countries" (the exact row-vs-country issue the B4 prompt fix targets). '
            'Run 2: answer correctly said "328 country-year observations." Same '
            "question, same prompt, different outcome -- the fix reduces but does not "
            "reliably guarantee correct phrasing from this model."
        ),
    },
    {
        "question": "Japan happiness score, 2015->2023",
        "accuracy": "Pass",
        "completeness": "Partial",
        "format": "Pass",
        "notes": (
            "Both runs correctly state the 2015 (5.987) and 2023 (6.129) endpoints, but "
            "both omit that the score actually declined 2016-2020 before recovering -- "
            '"generally increased" understates the real trend shape in both runs. Prose '
            "over a table for a 9-row tabular result in both; permitted by the prompt "
            "(table use is optional), not a violation, but a table would have shown the dip."
        ),
    },
    {
        "question": "Top 10 countries by wellbeing, 2023",
        "accuracy": "Pass",
        "completeness": "Pass",
        "format": "Run-dependent",
        "notes": (
            "Correct data, all 10 shown, synonym (wellbeing) resolved correctly in both "
            "runs. Run 1: rendered as a numbered list. Run 2: rendered as a proper "
            "Markdown table. Both allowed by the prompt's wording (table use is "
            "optional, not mandatory), but the inconsistency itself is notable."
        ),
    },
    {
        "question": "Compare avg income, Western Europe vs South Asia",
        "accuracy": "Run-dependent",
        "completeness": "Pass",
        "format": "Run-dependent",
        "notes": (
            'Correct groupby/mean in both runs. Run 1: formatted "GDP per Capita" as '
            'literal USD ("$4,599.31", "$3,287.56") -- misleading, since this column is '
            "a normalized WHR index (range ~0-11.66 in this dataset, confirmed via A3 "
            'profiling), not real dollars. Run 2: reported the same numbers plainly '
            '("approximately 3.29", "about 4.60") with no currency framing -- accurate. '
            "Same question, same code, different narrative risk each time."
        ),
    },
]


def print_b5_quality_table() -> None:
    """Print the B5 5-question benchmark quality table in report-ready Markdown."""
    section("TASK B5 -- BENCHMARK QUALITY TABLE (report-ready)")
    print(
        "\nBased on two consecutive real runs of the benchmark above against "
        "qwen2.5-coder:7b (Ollama), same questions and prompts both times. Code "
        "generation and sandbox execution were correct on 5/5 questions in BOTH runs "
        "(0 retries needed either time) -- every issue below is in the LLM's "
        "natural-language narrative, and for 3 of 5 questions the narrative quality "
        "differed between the two runs despite identical input. This run-to-run "
        "variance is itself the headline finding: don't trust a single benchmark run "
        "with a small local model as representative.\n"
    )
    header = "| # | Question | Accuracy | Completeness | Format | Notes |"
    sep = "|---|---|---|---|---|---|"
    print(header)
    print(sep)
    for i, row in enumerate(B5_QUALITY_RATINGS, start=1):
        print(f"| {i} | {row['question']} | {row['accuracy']} | {row['completeness']} | {row['format']} | {row['notes']} |")

    clean_both_runs = sum(
        1
        for row in B5_QUALITY_RATINGS
        if row["accuracy"] == "Pass" and row["completeness"] == "Pass" and row["format"] == "Pass"
    )
    run_dependent = sum(
        1
        for row in B5_QUALITY_RATINGS
        if "Run-dependent" in (row["accuracy"], row["completeness"], row["format"])
    )
    print(
        f"\nClean pass on all 3 dimensions in BOTH runs: {clean_both_runs}/5. "
        f"Run-dependent outcome (passed once, failed once, same input): {run_dependent}/5. "
        f"Consistent partial issue (same in both runs): {5 - clean_both_runs - run_dependent}/5."
    )


def main() -> None:
    """Run B3, B4, and B5 verification against the real dataset and configured provider."""
    try:
        provider = get_provider()
    except LLMProviderError as exc:
        print("LLM PROVIDER NOT CONFIGURED")
        print(str(exc))
        return

    connection, _cleaning_report = load_dataset()
    print(f"Using provider: {type(provider).__name__} (model={getattr(provider, 'model', '?')})")

    run_b3(connection, provider)
    run_b4(connection, provider)
    run_b5_error_handling_demo(connection)
    run_b5_benchmark(connection, provider)
    print_b5_quality_table()


if __name__ == "__main__":
    main()
