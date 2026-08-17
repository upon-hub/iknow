"""Deterministic chat intent router + rule-based fallback for the tutor chat.

No ML, no LLM calls — pure keyword matching with a priority order. This module
lets the chat endpoint short-circuit greetings (saving tokens) and stay usable
when the LLM is slow or unavailable by returning a calm, curriculum-appropriate
fallback reply per detected intent.

Intents (``classify_intent`` return values):
    practice, hint, explain, answer, greeting, other
"""

from __future__ import annotations

# Intent labels.
INTENT_PRACTICE = "practice"
INTENT_HINT = "hint"
INTENT_EXPLAIN = "explain"
INTENT_ANSWER = "answer"
INTENT_GREETING = "greeting"
INTENT_OTHER = "other"

# Ordered keyword rules. First match wins (priority high -> low).
# Keep these case-insensitive substring lists; order matters.
_INTENT_RULES: list[tuple[str, tuple[str, ...]]] = [
    # Greeting / courtesy — highest priority so "hi, can you explain X" still
    # counts as a greeting-classified turn (the caller decides whether to skip
    # the LLM; we only short-circuit pure greetings, but classify_intent stays
    # pure and lets the caller branch however it likes).
    (
        INTENT_GREETING,
        (
            "hello", "hi ", "hi,", "hi!", "hey", "good morning",
            "good afternoon", "good evening", "thanks", "thank you",
            "cheers", "cool", "nice", "ok thanks", "got it thanks",
        ),
    ),
    # Wants the final answer handed over.
    (
        INTENT_ANSWER,
        (
            "what is the answer", "what's the answer", "give me the answer",
            "just tell me the answer", "tell me the answer", "the answer is",
            "what's the solution", "give me the solution", "give up",
            "i give up", "i don't know the answer",
        ),
    ),
    # Stuck / wants a hint.
    (
        INTENT_HINT,
        (
            "hint", "stuck", "i'm stuck", "im stuck", "help me start",
            "don't know how to start", "where do i start", "how do i begin",
            "nudge", "a little help", "give me a clue",
        ),
    ),
    # Wants a practice question.
    (
        INTENT_PRACTICE,
        (
            "practice", "practice question", "give me a question",
            "let me try", "quiz me", "test me", "another question",
            "try one", "i want to try",
        ),
    ),
    # Wants a concept explanation.
    (
        INTENT_EXPLAIN,
        (
            "explain", "what is", "what's a", "how does", "how do you",
            "why does", "why is", "teach me", "i don't understand",
            "i dont understand", "walk me through", "clarify",
            "can you define", "definition of",
        ),
    ),
]

# Banned AI-filler phrases — used by tests; ``rule_fallback`` must never emit them.
BANNED_FILLER = (
    "as an ai",
    "i'm an ai",
    "as a language model",
    "i cannot",
    "i can't assist",
    "let's work through this together",
    "happy to help",
)


def classify_intent(text: str) -> str:
    """Classify a single user chat message into one of the small intent set.

    Pure, deterministic, case-insensitive keyword matching with a fixed
    priority order. Returns one of: ``practice``, ``hint``, ``explain``,
    ``answer``, ``greeting``, ``other``.
    """
    if not text or not text.strip():
        return INTENT_OTHER
    lowered = " " + text.lower().strip() + " "
    for intent, keywords in _INTENT_RULES:
        for kw in keywords:
            if kw in lowered:
                return intent
    return INTENT_OTHER


def rule_fallback(intent: str, concept_title: str) -> str:
    """Return a deterministic, curriculum-appropriate tutor reply per intent.

    ``concept_title`` is the human-readable concept name (snake_case already
    title-cased by the caller, e.g. "Wave Reflection"). Plain English, calm
    tutor tone, no AI-filler phrases, no mention of being an AI or a language
    model.
    """
    title = concept_title.replace("_", " ").title() if concept_title else "this concept"
    if intent == INTENT_GREETING:
        return (
            f"Hi — ready when you are. We're working on {title}; "
            "send a question or ask for a hint whenever you like."
        )
    if intent == INTENT_HINT:
        return (
            f"Let's take it one step at a time on {title}. "
            "What part of the question are you most unsure about? "
            "Start by naming the key idea you think applies here."
        )
    if intent == INTENT_ANSWER:
        return (
            f"I won't just hand over the answer for {title} — that won't help it "
            "stick. Try the next step yourself, and if you hit a wall I'll give "
            "you a hint. What's the first thing you'd do?"
        )
    if intent == INTENT_PRACTICE:
        return (
            f"Here's something to try for {title}: take the worked example and "
            "change one number, then rework it. Tell me what you get and we'll "
            "check it together."
        )
    if intent == INTENT_EXPLAIN:
        return (
            f"{title} in short: identify the key quantities, pick the relation "
            "that links them, then substitute and check units. Tell me which "
            "of those three you'd like to see first."
        )
    # INTENT_OTHER and anything unexpected.
    return (
        f"I'm here to help with {title}. Could you rephrase that a little? "
        "You can ask for an explanation, a hint, or a practice question."
    )


__all__ = [
    "BANNED_FILLER",
    "classify_intent",
    "rule_fallback",
    "INTENT_ANSWER",
    "INTENT_EXPLAIN",
    "INTENT_GREETING",
    "INTENT_HINT",
    "INTENT_OTHER",
    "INTENT_PRACTICE",
]