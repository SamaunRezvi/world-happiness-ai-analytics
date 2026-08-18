"""Manual verification script for Task B1 (schema-aware prompting) + B2 (pipeline).

Runs a set of varied natural-language questions through the full 3-phase
pipeline against the real cleaned dataset, using whichever provider is
configured via LLM_PROVIDER in backend/.env. Prints, per question: the
question, generated code, execution result, and final formatted answer.

The question set deliberately mixes: simple lookups, groupby aggregations,
filtered queries, a trend-over-time query, and several questions phrased
with informal synonyms (wellbeing/income/trust) to demonstrate B1's
synonym-mapping requirement across 10+ varied phrasings.

Also verifies the intent-classification fix (``llm.intent``): a set of
non-analytical inputs ("hello", "thanks", ...) must short-circuit before
Phase 1 instead of wasting a full pipeline run on an unanswerable
question -- and, critically, this same benchmark's 11 real questions
must ALL still be classified as analytical (zero false positives).

Usage (from backend/):
    python -m tests.verify_task_b1_b2
"""

from __future__ import annotations

import logging

from data.loader import load_dataset
from llm.pipeline import run_pipeline
from llm.provider import LLMProviderError, get_provider

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

# Verified by hand against the pre-fix pipeline (see the intent-classification
# fix's commit message for the full before/after): asking "hello" ran the full
# 3-phase pipeline, generated the arbitrary/nonsensical code
# `df[df["Country"] == "Albania"]` (which doesn't even satisfy the sandbox's
# "must assign to `result`" contract), failed execution, and took ~7.9s --
# all for an input that was never a real question.
BEFORE_FIX_HELLO_OBSERVED = {
    "code": 'df[df["Country"] == "Albania"]',
    "execution_success": False,
    "elapsed_total_seconds": 7.955,
}

# Deliberately mixes: exact heuristic-tier phrases ("hello", "hi", "thanks"),
# an LLM-classifier-tier case that isn't a literal greeting ("what can you
# do?", "who are you" -- these ask about the assistant, not the data), and
# one borderline-short-but-real question ("trend") that must NOT be
# misclassified as chit-chat despite being a single word.
CHITCHAT_CASES = ["hello", "hi", "thanks", "what can you do?", "who are you"]
NOT_CHITCHAT_EDGE_CASES = ["trend", "happiness", "top 5"]

QUESTIONS = [
    # Simple lookups / filters
    "What is the average happiness score in Western Europe?",
    "Which country had the highest happiness score in 2019?",
    "How many countries are in the Sub-Saharan Africa region?",
    # Groupby aggregations
    "What is the average GDP per capita by region?",
    "Which region has the lowest average generosity?",
    # Filtered queries
    "What is the average freedom score for countries with a happiness score above 6?",
    "How has Japan's happiness score changed from 2015 to 2023?",
    # Correlation
    "What is the correlation between social support and happiness score?",
    # Synonym-phrased (informal terms that must resolve to real columns)
    "Show me the top 10 countries by wellbeing in 2023.",
    "What is the average level of trust in government across all years?",
    "Compare average income between Western Europe and South Asia.",
]


def _run_intent_section(provider, connection) -> tuple[int, int]:
    """Run the chit-chat + not-chit-chat cases; return (passed, total)."""
    passed = 0
    total = 0

    print("=" * 80)
    print("INTENT CLASSIFICATION FIX -- BEFORE (recorded observation, not re-executed)")
    print("=" * 80)
    print('Question: "hello"')
    print(f"  Generated code:      {BEFORE_FIX_HELLO_OBSERVED['code']!r}")
    print(f"  Execution succeeded: {BEFORE_FIX_HELLO_OBSERVED['execution_success']}")
    print(f"  Elapsed (total):     {BEFORE_FIX_HELLO_OBSERVED['elapsed_total_seconds']:.3f}s")
    print("  -> ran the full 3-phase pipeline for an input that was never a question.\n")

    print("=" * 80)
    print("INTENT CLASSIFICATION FIX -- AFTER (live run, chit-chat cases)")
    print("=" * 80)
    for question in CHITCHAT_CASES:
        total += 1
        outcome = run_pipeline(question, provider, connection)
        elapsed = outcome.elapsed_seconds.get("total", 0.0)
        ok = outcome.is_chitchat
        passed += ok
        status = "PASS" if ok else "FAIL (should have been classified as chit-chat)"
        print(f'[{status}] "{question}"')
        print(f"  is_chitchat: {outcome.is_chitchat}  |  elapsed: {elapsed:.3f}s")
        print(f"  reply: {outcome.formatted_answer}\n")

    print("=" * 80)
    print("INTENT CLASSIFICATION FIX -- edge cases that must NOT be misclassified")
    print("=" * 80)
    for question in NOT_CHITCHAT_EDGE_CASES:
        total += 1
        outcome = run_pipeline(question, provider, connection)
        ok = not outcome.is_chitchat
        passed += ok
        status = "PASS" if ok else "FAIL (misclassified as chit-chat -- false positive!)"
        print(f'[{status}] "{question}"')
        print(f"  is_chitchat: {outcome.is_chitchat}  |  code: {outcome.code!r}\n")

    return passed, total


def main() -> None:
    """Run the intent-classification checks, then every question in QUESTIONS."""
    try:
        provider = get_provider()
    except LLMProviderError as exc:
        print("=" * 80)
        print("LLM PROVIDER NOT CONFIGURED")
        print("=" * 80)
        print(str(exc))
        return

    connection, _cleaning_report = load_dataset()

    print(f"Using provider: {type(provider).__name__} (model={getattr(provider, 'model', '?')})\n")

    intent_passed, intent_total = _run_intent_section(provider, connection)

    print("=" * 80)
    print(f"B1 BENCHMARK -- confirming no regression (all {len(QUESTIONS)} must be is_chitchat=False)")
    print("=" * 80)
    print(f"Running {len(QUESTIONS)} questions through the pipeline...\n")

    benchmark_false_positives: list[str] = []

    for i, question in enumerate(QUESTIONS, start=1):
        print("=" * 80)
        print(f"[{i}/{len(QUESTIONS)}] QUESTION: {question}")
        print("=" * 80)

        try:
            outcome = run_pipeline(question, provider, connection)
        except LLMProviderError as exc:
            print(f"PROVIDER ERROR: {exc}")
            continue

        print(f"is_chitchat: {outcome.is_chitchat}" + ("  <-- FALSE POSITIVE!" if outcome.is_chitchat else ""))
        if outcome.is_chitchat:
            benchmark_false_positives.append(question)

        print(f"\nGenerated code{' (after 1 retry)' if outcome.retried else ''}:")
        print(outcome.code)

        if not outcome.sandbox_result.success:
            print(f"\nEXECUTION FAILED: {outcome.error}")
            continue

        print("\nExecution result:")
        result_repr = outcome.to_dict()["result"]
        print(result_repr)

        print("\nFormatted answer:")
        print(outcome.formatted_answer)
        print()

    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Intent classification cases: {intent_passed}/{intent_total} passed")
    print(
        f"B1 benchmark false positives: {len(benchmark_false_positives)}/{len(QUESTIONS)} "
        f"({benchmark_false_positives if benchmark_false_positives else 'none'})"
    )


if __name__ == "__main__":
    main()
