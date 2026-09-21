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

Bands are NCEA ordinals: 0=N, 1=A, 2=M, 3=E (matches GradeBand IntEnum values).
"""

from __future__ import annotations

import re
from typing import Any

# NCEA ordinal constants (match the legacy GradeBand IntEnum).
N = 0  # NOT_ACHIEVED
A = 1  # ACHIEVED
M = 2  # MERIT
E = 3  # EXCELLENCE

_ANSWER_RE = re.compile(r"STUDENT ANSWER:\n(.*?)\n\nMARKING SCHEDULE CRITERIA:", re.DOTALL)
_STATUS_RE = re.compile(r'"status":\s*"(met|partial|not_met)"')
# The grade prompt lists valid band codes as: {"band": "N" | "A" | "M" | "E"} or
# {"band": "E" | "D" | ...} etc. Capture the quoted codes so the heuristic can
# map its NCEA ordinal onto whichever schema the pack is using. We stop at the
# first comma after the codes (before "reasoning") to avoid grabbing other keys.
_CODES_RE = re.compile(r'"band":\s*((?:"[^"]+"\s*\|\s*)+"[^"]+")\s*,')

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
_BAND_ENCODING: dict[int, list[str]] = {
    E: ["met", "met", "met"],
    M: ["met", "met", "partial"],
    A: ["partial", "partial", "partial"],
    N: ["not_met", "not_met", "not_met"],
}

# NCEA code lookup for the band ordinal returned by the grade call.
_BAND_CODE = {N: "N", A: "A", M: "M", E: "E"}


def band_code(ordinal: int) -> str:
    return _BAND_CODE.get(ordinal, "N")


def score_answer(answer: str) -> int:
    """Map a free-text answer to a grade band ordinal from transparent surface signals."""
    a = answer.lower().strip()
    words = re.findall(r"[a-z0-9λ=/.]+", a)
    if len(a) < 8 or len(words) < 3:
        return N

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
        return N
    if points <= 3:
        return A
    if points <= 5:
        return M
    return E


def _band_from_statuses(statuses: list[str]) -> int:
    if not statuses:
        return N
    avg = sum(_STATUS_VALUE[s] for s in statuses) / len(statuses)
    if avg >= 1.83:
        return E
    if avg >= 1.33:
        return M
    if avg >= 0.66:
        return A
    return N


def _extract_schema_codes(prompt: str) -> list[str] | None:
    """Pull the valid band codes out of the grade prompt, which lists them as
    ``{"band": "N" | "A" | "M" | "E"}`` (or A*-E, or 1-7). Returns the codes in
    the order they appear (lowest ordinal first, since the prompt is built from
    band_def.codes())."""
    m = _CODES_RE.search(prompt)
    if not m:
        return None
    codes = re.findall(r'"([^"]+)"', m.group(1))
    return codes or None


def _map_ordinal_to_schema_code(ncea_ordinal: int, prompt: str) -> str:
    """Map a NCEA ordinal (0..3) onto the target schema's code found in the prompt.

    The heuristic grader scores on the NCEA scale internally. When the pack uses a
    different schema (Cambridge A*-E, IB 1-7), we translate proportionally: the
    NCEA ordinal is mapped to a fraction of the NCEA range, then projected onto the
    target schema's range. This keeps the demo answer-responsive across curricula
    without a real LLM. (Live grading uses the real model and never hits this path.)
    """
    codes = _extract_schema_codes(prompt)
    if codes is None:
        # No codes found — assume NCEA.
        return band_code(ncea_ordinal)
    if len(codes) == 1:
        return codes[0]
    # NCEA has 4 bands (0..3). Map fractionally onto the target schema.
    ncea_frac = ncea_ordinal / 3.0  # 0.0 .. 1.0
    target_idx = round(ncea_frac * (len(codes) - 1))
    target_idx = max(0, min(target_idx, len(codes) - 1))
    return codes[target_idx]


class HeuristicLLMClient:
    """Offline, deterministic, answer-responsive. Demo/test fallback only."""

    def __init__(self, *, extract_model: str, grade_model: str) -> None:
        self.extract_model = extract_model
        self.grade_model = grade_model
        self.calls: list[tuple[str, str, str]] = []

    async def complete(
        self,
        *,
        system: str,
        prompt: str,
        model: str,
        history: list[tuple[str, str]] | None = None,
    ) -> str:
        """Offline, deterministic chat response for demo/tutor mode without secrets."""
        self.calls.append((model, system, prompt))
        lowered = prompt.lower()
        if "hint" in lowered:
            return (
                "Hint: start by identifying the variables you know and "
                "the quantity you need to find."
            )
        if "practice" in lowered:
            return (
                "Here’s a practice question: If a wave has frequency 5 Hz "
                "and wavelength 2 m, what is its speed?"
            )
        if "explain" in lowered:
            return (
                "Let’s break this down. First, recall the key definition. "
                "Then I’ll show you a worked example, then you try one."
            )
        return (
            "I see. Let’s work through this step by step — "
            "what do you think the first step should be?"
        )

    async def complete_json(self, *, system: str, prompt: str, model: str) -> dict[str, Any]:
        self.calls.append((model, system, prompt))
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
        band = _band_from_statuses(statuses)  # NCEA ordinal 0..3
        code = _map_ordinal_to_schema_code(band, prompt)
        return {
            "band": code,
            "reasoning": "Offline demo grading from answer content signals.",
            "confidence": 0.7,
        }
