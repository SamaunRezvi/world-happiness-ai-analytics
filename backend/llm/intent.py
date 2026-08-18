"""Conversational-intent classification for the AI Assistant (pipeline fix).

Bug this addresses: a non-analytical input like "hello" or "thanks" was
still sent through the full 3-phase pipeline (Task B2) -- the code-
generation model, given nothing real to work with, invented an arbitrary
filter (observed: ``df[df["Country"] == "Albania"]``), which then failed
the sandbox's "must assign to `result`" contract, wasting ~8-15s
(including a retry) on a call that could never produce a sensible answer.

This module adds a classification step *before* Phase 1: decide whether
the input is an analytical question about the dataset, or non-analytical
(greeting, thanks, small talk, "what can you do", unclear/empty). Two
tiers, in order:

1. A small, fixed set of exact-match greeting/acknowledgement phrases
   (case- and punctuation-insensitive) is classified instantly with no
   LLM call. Deliberately short and precise -- anything long or specific
   enough to plausibly be a real question is NOT in this list, so it
   falls through to tier 2 rather than risking a false positive here.
2. Anything else goes through one cheap LLM classification call with an
   explicit "if in doubt, treat it as a real question" bias. This
   project's existing B1 benchmark (11+ varied phrasings) must never be
   misrouted here, so the prompt is deliberately conservative: only a
   message that's clearly NOT asking about data gets classified as
   chit-chat.

If the classification call itself fails (provider error, invalid
response), this fails open -- treats the input as analytical and lets
the normal pipeline run -- rather than silently blocking a real question
a user asked (same "don't crash, don't silently misbehave" principle as
Task B5's response validation).
"""

from __future__ import annotations

import logging
import re

from llm.provider import LLMProvider, LLMProviderError
from llm.validation import validate_response

logger = logging.getLogger(__name__)

INTENT_CLASSIFICATION_MAX_TOKENS = 10

# The friendly reply shown for any input classified as non-analytical.
# A single fixed string, not an LLM-generated one: it makes no claim
# about the dataset, so there's nothing here that could be "fabricated
# data or fake results" (CLAUDE.md standing rule 2) -- and a canned reply
# for genuinely out-of-scope input is both honest and faster than
# spending a real LLM call on small talk too.
CHITCHAT_REPLY = (
    "Hi! I'm here to help you explore the World Happiness Report dataset (2015-2023). "
    "Ask me about happiness scores, GDP, social support, freedom, or any other wellbeing "
    'factor, by country, region, or year -- for example, "Which region has the highest '
    'happiness score?" or "How has Finland\'s happiness changed since 2015?"'
)

# Exact-match (after lowercasing + stripping surrounding punctuation)
# greeting/acknowledgement phrases -- classified as non-analytical with
# no LLM call.
_CHITCHAT_PHRASES = frozenset(
    {
        "hi", "hello", "hey", "hiya", "yo", "hi there", "hello there",
        "good morning", "good afternoon", "good evening",
        "thanks", "thank you", "thx", "ty", "cheers", "appreciate it",
        "ok", "okay", "cool", "nice", "great", "awesome", "got it",
        "bye", "goodbye", "see you", "later",
    }
)

_TRAILING_PUNCTUATION_RE = re.compile(r"[!.?,;:]+$")


def _normalize(text: str) -> str:
    """Lowercase and strip surrounding whitespace/trailing punctuation for exact matching."""
    return _TRAILING_PUNCTUATION_RE.sub("", text.strip().lower()).strip()


_INTENT_SYSTEM_PROMPT = """You classify a user's message to a data-analytics \
assistant for a World Happiness Report dataset (Happiness Score, GDP per \
Capita, Social Support, Life Expectancy, Freedom, Generosity, Corruption \
Perception -- by country, region, and year 2015-2023). Reply with EXACTLY \
one word: DATA_QUESTION or CHITCHAT.

DATA_QUESTION: any request for data, statistics, comparisons, trends, \
rankings, or analysis about the dataset -- including short, vague, or \
informally phrased ones.
CHITCHAT: greetings, thanks, small talk, or a general question about the \
assistant itself rather than the data (e.g. "what can you do?", "who are you?").

If you are at all unsure, or the message could plausibly be asking for data \
or analysis, reply DATA_QUESTION. Only reply CHITCHAT when the message is \
clearly NOT a request for data.

Examples:
"What is the average happiness score in Norway?" -> DATA_QUESTION
"Compare GDP between two regions" -> DATA_QUESTION
"trend" -> DATA_QUESTION
"Hello!" -> CHITCHAT
"Thanks, that's helpful" -> CHITCHAT
"What can you do?" -> CHITCHAT
"who are you" -> CHITCHAT

Reply with exactly one word, nothing else."""


def is_analytical_question(question: str, provider: LLMProvider) -> bool:
    """Classify ``question`` as an analytical data question vs. non-analytical input.

    Args:
        question: The user's raw input (not yet stripped/validated).
        provider: A configured ``LLMProvider`` for the tier-2 classification call.

    Returns:
        False only when confidently classified as non-analytical (empty,
        a known chit-chat phrase, or the LLM classifier said CHITCHAT).
        True otherwise, including when classification is inconclusive or
        fails -- fails open to the normal pipeline rather than risking a
        false positive on a real question.
    """
    normalized = _normalize(question)
    if not normalized:
        return False
    if normalized in _CHITCHAT_PHRASES:
        return False

    try:
        response = provider.generate(
            question, system=_INTENT_SYSTEM_PROMPT, max_tokens=INTENT_CLASSIFICATION_MAX_TOKENS
        )
    except LLMProviderError as exc:
        logger.warning("Intent classification provider error, failing open to analytical: %s", exc)
        return True

    validation = validate_response(response)
    if not validation.valid:
        logger.warning("Intent classification returned a %s response, failing open to analytical.", validation.issue)
        return True

    verdict = response.text.strip().upper()
    if "CHITCHAT" in verdict and "DATA_QUESTION" not in verdict:
        logger.info("Classified as non-analytical (chit-chat): %r", question)
        return False
    return True
