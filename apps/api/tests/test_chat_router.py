"""Unit tests for the deterministic chat intent router + rule fallback."""

from __future__ import annotations

import pytest

from edututor_api.services.chat_router import (
    BANNED_FILLER,
    INTENT_ANSWER,
    INTENT_EXPLAIN,
    INTENT_GREETING,
    INTENT_HINT,
    INTENT_OTHER,
    INTENT_PRACTICE,
    classify_intent,
    rule_fallback,
)

# ---------------------------------------------------------------------------
# classify_intent
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # greeting — priority over explain/practice substrings
        ("hi", INTENT_GREETING),
        ("Hello there", INTENT_GREETING),
        ("hey, quick question", INTENT_GREETING),
        ("thanks!", INTENT_GREETING),
        ("thank you", INTENT_GREETING),
        ("good morning", INTENT_GREETING),
        # answer — wants the final answer handed over
        ("what is the answer?", INTENT_ANSWER),
        ("what's the answer to this?", INTENT_ANSWER),
        ("just tell me the answer", INTENT_ANSWER),
        ("i give up", INTENT_ANSWER),
        # hint — stuck / wants a nudge
        ("i'm stuck", INTENT_HINT),
        ("can i have a hint?", INTENT_HINT),
        ("give me a clue", INTENT_HINT),
        ("where do i start?", INTENT_HINT),
        # practice — wants a question
        ("give me a practice question", INTENT_PRACTICE),
        ("quiz me", INTENT_PRACTICE),
        ("let me try one", INTENT_PRACTICE),
        ("test me on this", INTENT_PRACTICE),
        # explain — wants a concept explanation
        ("explain wave reflection", INTENT_EXPLAIN),
        ("what is refraction?", INTENT_EXPLAIN),
        ("i don't understand this", INTENT_EXPLAIN),
        ("teach me ohm's law", INTENT_EXPLAIN),
        # other — none of the above
        ("the sky is blue", INTENT_OTHER),
        ("foobar baz", INTENT_OTHER),
        ("", INTENT_OTHER),
        ("   ", INTENT_OTHER),
    ],
)
def test_classify_intent(text: str, expected: str) -> None:
    assert classify_intent(text) == expected


def test_classify_intent_is_case_insensitive() -> None:
    assert classify_intent("HI THERE") == INTENT_GREETING
    assert classify_intent("EXPLAIN THIS") == INTENT_EXPLAIN
    assert classify_intent("I'M STUCK") == INTENT_HINT


def test_classify_intent_priority_greeting_beats_explain() -> None:
    # "hi, can you explain X" — greeting wins by priority order.
    assert classify_intent("hi, can you explain refraction?") == INTENT_GREETING


def test_classify_intent_priority_answer_beats_hint() -> None:
    # asking for the answer takes priority over a hint keyword.
    assert classify_intent("i give up, give me a hint") == INTENT_ANSWER


def test_classify_intent_priority_hint_beats_practice() -> None:
    assert classify_intent("i'm stuck, give me a practice question") == INTENT_HINT


def test_classify_intent_returns_known_labels_only() -> None:
    valid = {
        INTENT_PRACTICE, INTENT_HINT, INTENT_EXPLAIN,
        INTENT_ANSWER, INTENT_GREETING, INTENT_OTHER,
    }
    samples = [
        "hello", "what is the answer", "i'm stuck", "quiz me",
        "explain this", "random noise", "", "   ",
    ]
    for s in samples:
        assert classify_intent(s) in valid


# ---------------------------------------------------------------------------
# rule_fallback
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("intent", [
    INTENT_GREETING, INTENT_HINT, INTENT_ANSWER,
    INTENT_PRACTICE, INTENT_EXPLAIN, INTENT_OTHER,
])
def test_rule_fallback_returns_non_empty(intent: str) -> None:
    out = rule_fallback(intent, "Wave Reflection")
    assert isinstance(out, str)
    assert out.strip() == out
    assert len(out) > 10


@pytest.mark.parametrize("intent", [
    INTENT_GREETING, INTENT_HINT, INTENT_ANSWER,
    INTENT_PRACTICE, INTENT_EXPLAIN, INTENT_OTHER,
])
def test_rule_fallback_no_banned_filler(intent: str) -> None:
    out = rule_fallback(intent, "Wave Reflection").lower()
    for phrase in BANNED_FILLER:
        assert phrase not in out, f"banned filler '{phrase}' in: {out}"


def test_rule_fallback_uses_concept_title() -> None:
    out = rule_fallback(INTENT_EXPLAIN, "ohm_s_law")
    assert "Ohm S Law" in out  # title-cased from snake_case


def test_rule_fallback_handles_empty_title() -> None:
    out = rule_fallback(INTENT_HINT, "")
    assert isinstance(out, str) and out.strip()
    # Should fall back to a generic phrase, not crash.
    assert "concept" in out.lower()


def test_rule_fallback_unknown_intent_still_returns_text() -> None:
    out = rule_fallback("totally_unknown_intent", "Refraction")
    assert isinstance(out, str) and out.strip()


def test_rule_fallback_answer_does_not_hand_over_answer() -> None:
    out = rule_fallback(INTENT_ANSWER, "Newton's Laws").lower()
    assert "i won't just hand over the answer" in out or "won't just hand" in out
    assert "hint" in out


def test_rule_fallback_greeting_is_short_welcome() -> None:
    out = rule_fallback(INTENT_GREETING, "Wave Reflection")
    assert out.startswith("Hi")


def test_rule_fallback_hint_asks_student_to_act() -> None:
    out = rule_fallback(INTENT_HINT, "Wave Reflection").lower()
    # A scaffold hint should prompt the student to take a step, not solve.
    assert "step" in out or "first" in out or "start" in out