"""In-memory conversation history for follow-up context awareness (Task B4).

Keeps the last N (default 5) question/answer pairs for one session.
In-memory only -- no persistence layer needed for this project's scope
(explicitly called out in the task: "in-memory is fine for now, no DB
needed"). ``run_pipeline`` reads the history to let the LLM resolve
references like "what about just for 2023?"; it does not itself decide
what gets stored -- the caller adds each turn explicitly after seeing the
result, and can ``reset()`` to start a new session.
"""

from __future__ import annotations

from collections import deque

DEFAULT_MAX_HISTORY = 5


class ConversationMemory:
    """A bounded, most-recent-N history of (question, answer) pairs."""

    def __init__(self, max_history: int = DEFAULT_MAX_HISTORY) -> None:
        """Create an empty session with room for ``max_history`` interactions."""
        self._history: deque[tuple[str, str]] = deque(maxlen=max_history)

    def add(self, question: str, answer: str) -> None:
        """Record one interaction, evicting the oldest if at capacity."""
        self._history.append((question, answer))

    def get_history(self) -> list[tuple[str, str]]:
        """Return the stored interactions, oldest first."""
        return list(self._history)

    def reset(self) -> None:
        """Clear all stored interactions (session reset)."""
        self._history.clear()

    def __len__(self) -> int:
        return len(self._history)
