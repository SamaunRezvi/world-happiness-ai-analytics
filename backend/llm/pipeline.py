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

Before Phase 1, ``llm.intent.is_analytical_question`` classifies the
input as an analytical data question or non-analytical chit-chat
(greeting, thanks, "what can you do", empty). Non-analytical input
short-circuits with a fixed friendly reply and never reaches code
generation -- fixes a real bug where "hello" was sent through the full
pipeline, produced an arbitrary/nonsensical filter, and wasted 8-15s on
a call that could never succeed.

Task B4 (conversation context): pass a ``ConversationMemory`` to include
recent Q&A history in the code-generation prompt, so follow-up questions
("what about just for 2023?") resolve against the prior turn. The
pipeline reads history but does not write to it -- the caller adds each
turn after seeing the result, and decides when to call ``memory.reset()``.

Task B5 (reliability): every LLM call is validated (empty/truncated
response) and every provider-level failure (unreachable, timeout, auth)
is caught here rather than propagated -- ``run_pipeline`` always returns
a ``PipelineResult`` with a clear ``error``/``formatting_error`` field
instead of raising, so a caller (e.g. a future Flask endpoint) never has
to handle an unhandled exception from an LLM call. Per-phase elapsed time
is recorded in ``PipelineResult.elapsed_seconds`` as the timing hook a
future "loading, Xs elapsed" UI indicator would read.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field

import duckdb
import pandas as pd

from data.loader import DEFAULT_TABLE_NAME, inspect_schema
from llm.intent import CHITCHAT_REPLY, is_analytical_question
from llm.memory import ConversationMemory
from llm.prompts import (
    build_code_generation_system_prompt,
    build_formatting_system_prompt,
    build_formatting_user_message,
    build_retry_user_message,
    format_history_context,
)
from llm.provider import LLMProvider, LLMProviderError
from llm.sandbox import SandboxResult, execute as sandbox_execute
from llm.validation import validate_response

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
    """Set when the pipeline could not produce a usable result at all
    (provider failure, invalid response, or execution failure after the
    retry) -- data-layer fields above are best-effort in that case."""
    formatting_error: str | None = None
    """Set only when Phase 1/2 succeeded (there IS a valid result) but
    Phase 3's narrative failed/was invalid -- distinct from ``error`` so a
    caller can still show the raw result even though the narrative failed."""
    elapsed_seconds: dict = field(default_factory=dict)
    """Per-phase wall-clock timing (see module docstring) -- e.g.
    ``{"phase1_generate": 1.2, "phase2_execute": 0.01, "phase3_format": 0.9,
    "total": 2.15}``, with ``retry_generate``/``retry_execute`` present
    only when a retry happened."""
    is_chitchat: bool = False
    """True when intent classification short-circuited before Phase 1 --
    ``formatted_answer`` is a fixed friendly reply, not a real analysis,
    so callers should not add this turn to conversation memory."""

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
            "formatting_error": self.formatting_error,
            "elapsed_seconds": self.elapsed_seconds,
            "is_chitchat": self.is_chitchat,
        }


def run_pipeline(
    question: str,
    provider: LLMProvider,
    connection: duckdb.DuckDBPyConnection,
    table_name: str = DEFAULT_TABLE_NAME,
    memory: ConversationMemory | None = None,
    dataframe: pd.DataFrame | None = None,
) -> PipelineResult:
    """Run one natural-language question through the full 3-phase pipeline.

    Never raises for LLM-side failures (Task B5) -- provider errors,
    empty responses, and truncated responses are all caught and reported
    via ``PipelineResult.error``/``formatting_error`` instead.

    Args:
        question: The user's natural-language question.
        provider: A configured ``LLMProvider`` (Ollama or Anthropic).
        connection: Open DuckDB connection containing the cleaned dataset.
        table_name: Name of the table to query. Also used to load the
            schema for prompt context, regardless of whether ``dataframe``
            overrides what the sandbox actually executes against.
        memory: Optional ``ConversationMemory`` (Task B4). If it has
            stored interactions, they're included as context so follow-up
            questions can be resolved. Not mutated -- the caller decides
            whether/what to add after seeing the result.
        dataframe: Optional pre-filtered DataFrame to hand to the sandbox
            instead of the full ``table_name`` table (Task C3: lets the AI
            Assistant tab respect the dashboard's global filter panel).
            Falls back to ``SELECT * FROM {table_name}`` when omitted.

    Returns:
        A ``PipelineResult`` capturing every phase's output and timing.
    """
    total_start = time.perf_counter()
    elapsed: dict[str, float] = {}

    def _fail(error_msg: str, sandbox_result: SandboxResult | None = None, code: str = "", initial_code: str = "") -> PipelineResult:
        logger.warning(error_msg)
        elapsed["total"] = time.perf_counter() - total_start
        return PipelineResult(
            question=question,
            code=code,
            sandbox_result=sandbox_result or SandboxResult(success=False, error=error_msg, error_type="PipelineError"),
            retried=False,
            initial_code=initial_code,
            formatted_answer=None,
            error=error_msg,
            elapsed_seconds=elapsed,
        )

    t_intent = time.perf_counter()
    analytical = is_analytical_question(question, provider)
    elapsed["intent_classification"] = time.perf_counter() - t_intent

    if not analytical:
        logger.info("Classified as non-analytical, skipping the pipeline: %r", question)
        elapsed["total"] = time.perf_counter() - total_start
        return PipelineResult(
            question=question,
            code="",
            sandbox_result=SandboxResult(success=True, result=None),
            retried=False,
            initial_code="",
            formatted_answer=CHITCHAT_REPLY,
            error=None,
            elapsed_seconds=elapsed,
            is_chitchat=True,
        )

    schema = inspect_schema(connection, table_name)
    system_prompt = build_code_generation_system_prompt(schema)
    df = dataframe if dataframe is not None else connection.execute(f"SELECT * FROM {table_name}").df()
    history_context = format_history_context(memory.get_history() if memory else None)

    logger.info("Phase 1 (generate): %s", question)
    try:
        response1 = provider.generate(f"{history_context}{question}", system=system_prompt, max_tokens=CODE_GENERATION_MAX_TOKENS)
    except LLMProviderError as exc:
        return _fail(f"LLM provider error during code generation: {exc}")
    elapsed["phase1_generate"] = response1.elapsed_seconds

    validation1 = validate_response(response1)
    if not validation1.valid:
        return _fail(f"LLM returned a {validation1.issue} response during code generation.")

    initial_code = _strip_code_fences(response1.text)
    code = initial_code

    logger.info("Phase 2 (execute, attempt 1)")
    t0 = time.perf_counter()
    result = sandbox_execute(initial_code, df)
    elapsed["phase2_execute"] = time.perf_counter() - t0

    retried = False
    if not result.success:
        logger.info("Phase 2 attempt 1 failed (%s); retrying via Phase 1", result.error_type)
        retry_prompt = build_retry_user_message(question, initial_code, result.error or "Unknown error")
        try:
            response_retry = provider.generate(
                f"{history_context}{retry_prompt}", system=system_prompt, max_tokens=CODE_GENERATION_MAX_TOKENS
            )
        except LLMProviderError as exc:
            return _fail(
                f"LLM provider error during retry: {exc}",
                sandbox_result=result,
                code=initial_code,
                initial_code=initial_code,
            )
        elapsed["retry_generate"] = response_retry.elapsed_seconds

        validation_retry = validate_response(response_retry)
        if not validation_retry.valid:
            return _fail(
                f"LLM returned a {validation_retry.issue} response during retry.",
                sandbox_result=result,
                code=initial_code,
                initial_code=initial_code,
            )

        code = _strip_code_fences(response_retry.text)
        retried = True

        logger.info("Phase 2 (execute, attempt 2 / retry)")
        t1 = time.perf_counter()
        result = sandbox_execute(code, df)
        elapsed["retry_execute"] = time.perf_counter() - t1

    if not result.success:
        error = f"Execution failed after {'a retry' if retried else 'the initial attempt'}: {result.error}"
        logger.warning(error)
        elapsed["total"] = time.perf_counter() - total_start
        return PipelineResult(
            question=question,
            code=code,
            sandbox_result=result,
            retried=retried,
            initial_code=initial_code,
            formatted_answer=None,
            error=error,
            elapsed_seconds=elapsed,
        )

    # Execution succeeded from here on -- a Phase 3 failure is reported via
    # formatting_error (not error), since the raw result is still valid.
    logger.info("Phase 3 (format)")
    result_repr = _represent_result(result.result)
    formatting_system = build_formatting_system_prompt()
    formatting_user = build_formatting_user_message(question, code, result_repr)

    t2 = time.perf_counter()
    try:
        response3 = provider.generate(formatting_user, system=formatting_system, max_tokens=FORMATTING_MAX_TOKENS)
        elapsed["phase3_format"] = time.perf_counter() - t2
    except LLMProviderError as exc:
        elapsed["phase3_format"] = time.perf_counter() - t2
        elapsed["total"] = time.perf_counter() - total_start
        logger.warning("Phase 3 provider error: %s", exc)
        return PipelineResult(
            question=question,
            code=code,
            sandbox_result=result,
            retried=retried,
            initial_code=initial_code,
            formatted_answer=None,
            error=None,
            formatting_error=f"LLM provider error during formatting: {exc}",
            elapsed_seconds=elapsed,
        )

    validation3 = validate_response(response3)
    elapsed["total"] = time.perf_counter() - total_start
    if not validation3.valid:
        logger.warning("Phase 3 response %s", validation3.issue)
        return PipelineResult(
            question=question,
            code=code,
            sandbox_result=result,
            retried=retried,
            initial_code=initial_code,
            formatted_answer=None,
            error=None,
            formatting_error=f"LLM returned a {validation3.issue} response during formatting.",
            elapsed_seconds=elapsed,
        )

    return PipelineResult(
        question=question,
        code=code,
        sandbox_result=result,
        retried=retried,
        initial_code=initial_code,
        formatted_answer=response3.text.strip(),
        error=None,
        elapsed_seconds=elapsed,
    )
