"""Offline heuristic grader — makes the DEMO real without an API key.

`demo-sell-build`: a demo has to feel real. A fixed stub that always returns the same
band looks fake. This client reads the student's actual answer and scores it from
transparent textual signals (correct calculation, units, explanation vocabulary,
causal linking, wrong-physics tells), so a good answer earns Merit/Excellence and
garbage earns Not Achieved — live, offline, with no secret.

It implements the same ``LLMClient`` protocol as the real Anthropic client and routes
through the same two-call pipeline (extract -> grade). When ANTHROPIC_API_KEY is set,
the app uses the real model instead; this is strictly a no-key fallback for demos and
tests. It is NOT a marking engine for real grades (that bar is the Claude pipeline
measured by marking_eval).
"""

from __future__ import annotations

import re
from typing import Any

from edututor_api.models.domain.marking import GradeBand

_ANSWER_RE = re.compile(r"STUDENT ANSWER:\n(.*?)\n\nMARKING SCHEDULE CRITERIA:", re.DOTALL)
_STATUS_RE = re.compile(r'"status":\s*"(met|partial|not_met)"')

_EXPLAIN_TERMS = (
    "because", "frequency", "constant", "wavelength", "speed", "reflect", "refract",
    "angle", "normal", "amplitude", "interfere", "diffract", "crest", "trough", "medium",
)
_LINK_TERMS = (
    "so ", "therefore", "since", "thus", "as a result", "proportion",
    "stays the same", "does not change", "in proportion", "which means",
)
_WRONG_TELLS = ("wind", "heavier", "pushes it", "i think", "dunno", "not sure", "maybe")

_STATUS_VALUE = {"met": 2.0, "partial": 1.0, "not_met": 0.0}
# Status encoding per band: lets the grade call recover the band the extract call found,
# using only honest met/partial/not_met semantics (no out-of-band markers).
_BAND_ENCODING: dict[GradeBand, list[str]] = {
    GradeBand.EXCELLENCE: ["met", "met", "met"],
    GradeBand.MERIT: ["met", "met", "partial"],
    GradeBand.ACHIEVED: ["partial", "partial", "partial"],
    GradeBand.NOT_ACHIEVED: ["not_met", "not_met", "not_met"],
}


def score_answer(answer: str) -> GradeBand:
    """Map a free-text answer to a grade band from transparent surface signals."""
    a = answer.lower().strip()
    words = re.findall(r"[a-z0-9λ=/.]+", a)
    if len(a) < 8 or len(words) < 3:
        return GradeBand.NOT_ACHIEVED

    has_calc = bool(re.search(r"\d", a) and re.search(r"[=×x*/]", a))
    has_unit = bool(re.search(r"\b(m/s|hz|metres?|seconds?|degrees?)\b", a))
    explain = sum(term in a for term in _EXPLAIN_TERMS)
    links = sum(term in a for term in _LINK_TERMS)
    long_answer = len(words) >= 25

    points = 0.0
    points += 2 if has_calc else 0
    points += 1 if has_unit else 0
    points += min(explain, 3)
    points += min(links, 2)
    points += 1 if long_answer else 0

    if any(tell in a for tell in _WRONG_TELLS):
        points = min(points, 1.0)

    if points <= 1:
        return GradeBand.NOT_ACHIEVED
    if points <= 3:
        return GradeBand.ACHIEVED
    if points <= 5:
        return GradeBand.MERIT
    return GradeBand.EXCELLENCE


def _band_from_statuses(statuses: list[str]) -> GradeBand:
    if not statuses:
        return GradeBand.NOT_ACHIEVED
    avg = sum(_STATUS_VALUE[s] for s in statuses) / len(statuses)
    if avg >= 1.83:
        return GradeBand.EXCELLENCE
    if avg >= 1.33:
        return GradeBand.MERIT
    if avg >= 0.66:
        return GradeBand.ACHIEVED
    return GradeBand.NOT_ACHIEVED


class HeuristicLLMClient:
    """Offline, deterministic, answer-responsive. Demo/test fallback only."""

    def __init__(self, *, extract_model: str, grade_model: str) -> None:
        self.extract_model = extract_model
        self.grade_model = grade_model
        self.calls: list[tuple[str, str]] = []

    async def complete_json(self, *, system: str, prompt: str, model: str) -> dict[str, Any]:
        self.calls.append((model, prompt))
        if model == self.extract_model:
            return self._extract(prompt)
        return self._grade(prompt)

    def _extract(self, prompt: str) -> dict[str, Any]:
        match = _ANSWER_RE.search(prompt)
        answer = match.group(1).strip() if match else ""
        band = score_answer(answer)
        statuses = _BAND_ENCODING[band]
        return {
            "evidence": [
                {"criterion_id": f"c{i}", "status": status, "justification": "heuristic"}
                for i, status in enumerate(statuses)
            ]
        }

    def _grade(self, prompt: str) -> dict[str, Any]:
        statuses = _STATUS_RE.findall(prompt)
        band = _band_from_statuses(statuses)
        return {
            "band": band.code,
            "reasoning": "Offline demo grading from answer content signals.",
            "confidence": 0.7,
        }
