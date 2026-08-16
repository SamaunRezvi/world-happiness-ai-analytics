"""Manual verification script for Task B1 (schema-aware prompting) + B2 (pipeline).

Runs a set of varied natural-language questions through the full 3-phase
pipeline against the real cleaned dataset, using whichever provider is
configured via LLM_PROVIDER in backend/.env. Prints, per question: the
question, generated code, execution result, and final formatted answer.

The question set deliberately mixes: simple lookups, groupby aggregations,
filtered queries, a trend-over-time query, and several questions phrased
with informal synonyms (wellbeing/income/trust) to demonstrate B1's
synonym-mapping requirement across 10+ varied phrasings.

Usage (from backend/):
    python -m tests.verify_task_b1_b2
"""

from __future__ import annotations

import logging

from data.loader import load_dataset
from llm.pipeline import run_pipeline
from llm.provider import LLMProviderError, get_provider

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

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


def main() -> None:
    """Run every question in QUESTIONS through the pipeline and print results."""
    try:
        provider = get_provider()
    except LLMProviderError as exc:
        print("=" * 80)
        print("LLM PROVIDER NOT CONFIGURED")
        print("=" * 80)
        print(str(exc))
        return

    connection, _cleaning_report = load_dataset()

    print(f"Using provider: {type(provider).__name__} (model={getattr(provider, 'model', '?')})")
    print(f"Running {len(QUESTIONS)} questions through the pipeline...\n")

    for i, question in enumerate(QUESTIONS, start=1):
        print("=" * 80)
        print(f"[{i}/{len(QUESTIONS)}] QUESTION: {question}")
        print("=" * 80)

        try:
            outcome = run_pipeline(question, provider, connection)
        except LLMProviderError as exc:
            print(f"PROVIDER ERROR: {exc}")
            continue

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


if __name__ == "__main__":
    main()
