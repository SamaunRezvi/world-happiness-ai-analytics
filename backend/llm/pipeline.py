"""3-phase text-to-code pipeline (Task B2): generate -> execute -> format.

Phase 1 (Code Generation): send the question plus a schema-aware system
prompt to the configured LLM provider, get back pandas code.
Phase 2 (Sandboxed Execution): run that code through ``llm.sandbox``.
Phase 3 (Result Formatting): if execution succeeded, send the result back
to the LLM for a Markdown-formatted, non-technical answer.

If Phase 2 fails, the error is sent back to the LLM once for a single
auto-retry with corrected code (Task B2's specified retry policy), then
re-executed. If it fails again, the pipeline stops and reports a clear
error -- no unbounded retry loop.
"""

from __future__ import annotations

import logging
import re

import duckdb
import pandas as pd
from dataclasses import dataclass

from data.loader import DEFAULT_TABLE_NAME, inspect_schema
from llm.prompts import (
    build_code_generation_system_prompt,
    build_formatting_system_prompt,
    build_formatting_user_message,
    build_retry_user_message,
)
from llm.provider import LLMProvider, LLMProviderError
from llm.sandbox import SandboxResult, execute as sandbox_execute

logger = logging.getLogger(__name__)

# Code is a short pandas expression/block; formatted answers are a few
# sentences of Markdown. Both comfortably fit well under typical model
# output limits, so fixed, modest ceilings keep latency predictable.
CODE_GENERATION_MAX_TOKENS = 512
FORMATTING_MAX_TOKENS = 1024

_CODE_FENCE_RE = re.compile(r"^```(?:python)?\s*|\s*```$", re.MULTILINE)


def _strip_code_fences(text: str) -> str:
    """Strip markdown code fences the model may have added despite instructions.

    A defensive fallback -- the system prompt explicitly forbids fences,
    but smaller/local models don't always comply.
    """
    return _CODE_FENCE_RE.sub("", text).strip()


def _represent_result(value: object, max_rows: int = 30) -> str:
    """Render a sandbox result (scalar, Series, or DataFrame) as text for Phase 3."""
    if isinstance(value, pd.DataFrame):
        return value.to_string(index=False, max_rows=max_rows)
    if isinstance(value, pd.Series):
        return value.to_string(max_rows=max_rows)
    return str(value)


@dataclass
class PipelineResult:
    """Full record of one question's run through the 3-phase pipeline."""

    question: str
    code: str
    """The code actually executed (the retry's code, if a retry happened)."""
    sandbox_result: SandboxResult
    retried: bool
    initial_code: str
    """The first code generated, before any retry (for benchmark/report use)."""
    formatted_answer: str | None
    error: str | None
    """Set only when the pipeline gave up (execution failed after the retry)."""

    def to_dict(self) -> dict:
        """Return a JSON-serializable dict representation."""
        return {
            "question": self.question,
            "code": self.code,
            "initial_code": self.initial_code,
            "retried": self.retried,
            "execution_success": self.sandbox_result.success,
            "execution_error": self.sandbox_result.error,
            "result": None if not self.sandbox_result.success else _represent_result(self.sandbox_result.result),
            "formatted_answer": self.formatted_answer,
            "error": self.error,
        }


def run_pipeline(
    question: str,
    provider: LLMProvider,
    connection: duckdb.DuckDBPyConnection,
    table_name: str = DEFAULT_TABLE_NAME,
) -> PipelineResult:
    """Run one natural-language question through the full 3-phase pipeline.

    Args:
        question: The user's natural-language question.
        provider: A configured ``LLMProvider`` (Ollama or Anthropic).
        connection: Open DuckDB connection containing the cleaned dataset.
        table_name: Name of the table to query.

    Returns:
        A ``PipelineResult`` capturing every phase's output, including the
        retry if one occurred.

    Raises:
        LLMProviderError: If the provider itself is unreachable/misconfigured
            (propagated, not swallowed -- this is an infrastructure failure,
            not a "bad generated code" failure the retry policy covers).
    """
    schema = inspect_schema(connection, table_name)
    system_prompt = build_code_generation_system_prompt(schema)
    df = connection.execute(f"SELECT * FROM {table_name}").df()

    logger.info("Phase 1 (generate): %s", question)
    raw_code = provider.generate(question, system=system_prompt, max_tokens=CODE_GENERATION_MAX_TOKENS)
    initial_code = _strip_code_fences(raw_code)

    logger.info("Phase 2 (execute, attempt 1)")
    result = sandbox_execute(initial_code, df)
    code = initial_code
    retried = False

    if not result.success:
        logger.info("Phase 2 attempt 1 failed (%s); retrying via Phase 1", result.error_type)
        retry_prompt = build_retry_user_message(question, initial_code, result.error or "Unknown error")
        raw_retry = provider.generate(retry_prompt, system=system_prompt, max_tokens=CODE_GENERATION_MAX_TOKENS)
        code = _strip_code_fences(raw_retry)
        retried = True

        logger.info("Phase 2 (execute, attempt 2 / retry)")
        result = sandbox_execute(code, df)

    if not result.success:
        error = f"Execution failed after {'a retry' if retried else 'the initial attempt'}: {result.error}"
        logger.warning(error)
        return PipelineResult(
            question=question,
            code=code,
            sandbox_result=result,
            retried=retried,
            initial_code=initial_code,
            formatted_answer=None,
            error=error,
        )

    logger.info("Phase 3 (format)")
    result_repr = _represent_result(result.result)
    formatting_system = build_formatting_system_prompt()
    formatting_user = build_formatting_user_message(question, code, result_repr)
    formatted_answer = provider.generate(formatting_user, system=formatting_system, max_tokens=FORMATTING_MAX_TOKENS)

    return PipelineResult(
        question=question,
        code=code,
        sandbox_result=result,
        retried=retried,
        initial_code=initial_code,
        formatted_answer=formatted_answer.strip(),
        error=None,
    )
