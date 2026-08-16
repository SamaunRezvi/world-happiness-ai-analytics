"""Sandboxed execution of LLM-generated pandas code (Task B2).

Security model (documented per CLAUDE.md standing rule 7 -- this rationale
is intended to also go into the report's security section verbatim):

LLM-generated code is untrusted input, even though it comes from a
provider we chose -- the model can hallucinate, be prompt-injected via a
crafted question, or simply generate something dangerous by mistake. This
module treats every generated snippet as hostile and executes it under
layered restrictions rather than trusting the prompt instructions alone
("don't do X") to hold:

1. **Static AST check (deny dangerous constructs).** Before any execution,
   the code is parsed and walked for: ``import``/``from...import``
   statements, dunder attribute access (``__class__``, ``__globals__``,
   etc. -- the standard route to escaping a restricted exec() sandbox via
   object introspection), calls to explicitly forbidden names
   (``eval``, ``exec``, ``compile``, ``open``, ``__import__``, ``input``,
   ``getattr``/``setattr``, ``os``, ``sys``, ...), and pandas/​file I/O
   methods (``to_csv``, ``read_sql``, ``to_pickle``, etc.) that would
   allow file or network access *through* the `pd`/`df` objects we
   deliberately expose, without needing an import at all.
2. **Allowlisted execution namespace (not a denylist at runtime).** The
   code executes via ``exec()`` with a ``__builtins__`` dict containing
   only a small set of safe built-in functions (``len``, ``sum``, ``str``,
   etc.) -- everything else, including ``__import__`` itself, is simply
   absent from the namespace rather than removed after the fact. Globals
   expose only ``pd`` (pandas) and a *copy* of the dataframe as ``df``, so
   even a successful escape has nothing else reachable to touch.
3. **Single-contract output.** The generated code must assign its answer
   to a variable named ``result``; nothing else is read back, so there is
   no way for the code to smuggle extra behavior through a return value.
4. **Execution timeout.** Wrapped in a single-worker thread pool with a
   wall-clock timeout, so a runaway or accidental infinite loop can't hang
   the request indefinitely.

Explicit limitation (stated here, not hidden): this is process-level
Python sandboxing, not OS-level isolation (a container, gVisor, a
subprocess with resource limits). A sufficiently creative adversary with
unrestricted code execution and enough attempts can potentially still find
gaps in a pure-Python sandbox -- there is academic literature on exactly
this. For this project's threat model (an LLM occasionally generating
sloppy or mildly wrong code against a fixed local CSV, not an actively
malicious external user submitting arbitrary code), the layered
static+allowlist approach is an appropriate, honestly-scoped defense, not
a claim of airtight security. Deployed for real untrusted users, this
would need real process/container isolation. Also, Python threads cannot
be forcibly killed: the wall-clock timeout aborts the *caller's wait*, but
a genuinely runaway thread will keep running in the background until it
finishes or the process exits -- true preemptive termination needs OS-level
process isolation, out of scope here.
"""

from __future__ import annotations

import ast
import threading
from dataclasses import dataclass
from typing import Any

import pandas as pd

# Small, deliberately minimal set of safe built-ins. Notably absent:
# __import__, eval, exec, compile, open, input, getattr/setattr/delattr,
# globals/locals/vars, breakpoint, exit/quit -- these are the standard
# building blocks for escaping a restricted exec() sandbox.
ALLOWED_BUILTINS: dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "range": range,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "True": True,
    "False": False,
    "None": None,
}

# Names that must never be referenced or called, even though most of them
# are already unreachable (no import allowed, not in ALLOWED_BUILTINS) --
# checking explicitly gives a clear security-intent error instead of a
# generic NameError, and defends against future changes to the allowlist.
FORBIDDEN_NAMES: frozenset[str] = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "open",
        "__import__",
        "input",
        "globals",
        "locals",
        "vars",
        "getattr",
        "setattr",
        "delattr",
        "breakpoint",
        "exit",
        "quit",
        "os",
        "sys",
        "subprocess",
        "socket",
    }
)

# pandas/file-I/O methods reachable through the `pd` module or `df` object
# we deliberately expose -- these need no import, so they're blocked by
# name at the AST level instead.
FORBIDDEN_ATTRS: frozenset[str] = frozenset(
    {
        "to_csv", "to_excel", "to_json", "to_html", "to_sql", "to_pickle",
        "to_hdf", "to_parquet", "to_feather", "to_stata", "to_clipboard",
        "read_csv", "read_excel", "read_json", "read_html", "read_sql",
        "read_pickle", "read_hdf", "read_parquet", "read_table",
        "read_clipboard", "read_fwf", "read_gbq", "read_orc", "read_sas",
        "read_spss", "read_xml",
    }
)

DEFAULT_TIMEOUT_SECONDS = 5.0


class SandboxError(Exception):
    """Raised for static-check violations (before any code runs)."""


@dataclass
class SandboxResult:
    """Outcome of a sandboxed execution."""

    success: bool
    result: Any = None
    error: str | None = None
    error_type: str | None = None


def _static_check(code: str) -> None:
    """Parse and walk the AST, rejecting any disallowed construct.

    Raises:
        SandboxError: If the code fails to parse or contains a disallowed
            construct (import, dunder access, forbidden name/call).
    """
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        raise SandboxError(f"Syntax error in generated code: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise SandboxError("Import statements are not allowed in generated code.")

        if isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                raise SandboxError(f"Access to dunder attribute '{node.attr}' is not allowed.")
            if node.attr in FORBIDDEN_ATTRS:
                raise SandboxError(f"Method '{node.attr}' (file/network I/O) is not allowed.")

        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            raise SandboxError(f"Use of '{node.id}' is not allowed in generated code.")


def execute(
    code: str,
    df: pd.DataFrame,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> SandboxResult:
    """Execute LLM-generated pandas code against ``df`` in a restricted sandbox.

    See the module docstring for the full security model and its
    explicitly stated limitations.

    Args:
        code: The generated Python/pandas code. Must assign its answer to
            a variable named ``result``.
        df: The dataframe the code should operate on. A copy is passed
            into the sandbox so the generated code cannot mutate the
            caller's dataframe.
        timeout_seconds: Wall-clock limit on execution.

    Returns:
        A ``SandboxResult`` -- either ``success=True`` with ``result`` set,
        or ``success=False`` with ``error``/``error_type`` describing what
        went wrong (for the Task B2 auto-retry to act on).
    """
    try:
        _static_check(code)
    except SandboxError as exc:
        return SandboxResult(success=False, error=str(exc), error_type="SecurityError")

    # A plain daemon thread, not concurrent.futures.ThreadPoolExecutor: the
    # executor registers an atexit hook that joins every worker thread it
    # ever created, so a single genuinely runaway execution (e.g. an
    # infinite loop) would hang the *entire process* at shutdown, not just
    # this request -- silently defeating the timeout for everyone. A daemon
    # thread lets the interpreter exit regardless of whether the sandboxed
    # code ever finishes.
    outcome: dict[str, Any] = {}

    def _run() -> None:
        try:
            safe_globals: dict[str, Any] = {"__builtins__": ALLOWED_BUILTINS, "pd": pd}
            safe_locals: dict[str, Any] = {"df": df.copy()}
            exec(code, safe_globals, safe_locals)  # noqa: S102 -- sandboxed, see module docstring
            outcome["locals"] = safe_locals
        except Exception as exc:  # noqa: BLE001 -- deliberately broad: any failure in
            # untrusted code must be caught and reported, not propagated.
            outcome["exception"] = exc

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    thread.join(timeout=timeout_seconds)

    if thread.is_alive():
        return SandboxResult(
            success=False,
            error=f"Execution exceeded the {timeout_seconds}s timeout.",
            error_type="TimeoutError",
        )

    if "exception" in outcome:
        exc = outcome["exception"]
        return SandboxResult(success=False, error=f"{type(exc).__name__}: {exc}", error_type=type(exc).__name__)

    safe_locals = outcome.get("locals", {})
    if "result" not in safe_locals:
        return SandboxResult(
            success=False,
            error="Generated code did not assign a 'result' variable.",
            error_type="ContractError",
        )

    return SandboxResult(success=True, result=safe_locals["result"])
