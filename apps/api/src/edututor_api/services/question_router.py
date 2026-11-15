"""Question → course auto-routing for the free-ask entry point.

Pure, I/O-free scoring so it is unit-testable. Given a student's free-form
question, rank curriculum packs by how strongly the question's terms match the
pack's subject / cluster / title / concept titles / authored content, preferring
the student's already-selected packs as a prior (the "memory" that makes this
better than a bare ChatGPT).

The heavy signal is the *cluster* and the authored concept content, because the
subject field is inconsistent across curricula (NCEA L1 physics packs are filed
under subject ``science``, while Cambridge IGCSE physics is subject ``physics``).
Cluster names (``waves``, ``mechanics``, ``biology``, ``algebra``, ...) are the
reliable discriminator.
"""

from __future__ import annotations

import re
from typing import Any

# High-signal terms a kid would type that don't necessarily appear verbatim in
# concept titles, mapped to the cluster they strongly indicate. Used as a boost.
CLUSTER_HINTS: dict[str, set[str]] = {
    "algebra": {
        "equation", "solve", "solving", "factor", "factorise", "quadratic",
        "simplify", "variable", "expression", "polynomial", "inequality",
        "substitution", "expand", "bracket", "algebra", "unknown", "x", "y",
    },
    "calculus": {
        "derivative", "integral", "differentiate", "differentiation",
        "integration", "rate of change", "tangent", "gradient function",
        "limit", "calculus", "chain rule", "stationary point", "area under",
    },
    "statistics": {
        "probability", "mean", "median", "mode", "standard deviation",
        "distribution", "variance", "histogram", "box plot", "sample",
        "data", "statistics", "correlation", "outlier",
    },
    "linear": {
        "linear", "straight line", "slope", "intercept", "gradient",
        "coordinate", "y = mx", "line graph", "simultaneous",
    },
    "mechanics": {
        "force", "motion", "acceleration", "velocity", "momentum", "newton",
        "friction", "gravity", "projectile", "incline", "kinematics",
        "dynamics", "mass", "weight", "tension", "equilibrium",
    },
    "electricity": {
        "circuit", "current", "voltage", "resistance", "ohm", "charge",
        "electric", "series", "parallel", "resistor", "power", "bulb",
        "battery", "electricity", "ampere", "volt",
    },
    "waves": {
        "wave", "frequency", "wavelength", "amplitude", "light", "sound",
        "refraction", "reflection", "diffraction", "period", "transverse",
        "longitudinal", "wave speed", "lens", "mirror", "electromagnetic",
    },
    "energy": {
        "energy", "work", "kinetic", "potential", "heat", "thermal", "power",
        "joule", "efficiency", "energy transfer",
    },
    "motion": {
        "speed", "distance", "displacement", "velocity", "acceleration",
        "distance-time", "motion", "average speed",
    },
    "measurements": {
        "measurement", "units", "significant figures", "uncertainty",
        "si unit", "error", "precision", "accuracy",
    },
    "biology": {
        "cell", "heart", "dna", "photosynthesis", "respiration", "gene",
        "organism", "enzyme", "blood", "circulation", "plant", "animal",
        "ecosystem", "mitosis", "evolution", "bacteria", "virus", "nervous",
        "digestion", "chromosome", "protein", "biology", "habitat",
    },
    "chemistry": {
        "atom", "molecule", "element", "compound", "reaction", "acid", "base",
        "bond", "electron", "ion", "periodic", "mole", "titration",
        "oxidation", "redox", "chemistry", "chemical", "proton", "neutron",
        "catalyst", "solution", "ph",
    },
    "earth_science": {
        "earth", "rock", "plate", "tectonic", "climate", "volcano",
        "earthquake", "weather", "ocean", "geology", "atmosphere", "fossil",
        "erosion", "magma", "soil",
    },
}

_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for",
    "with", "is", "are", "was", "were", "be", "been", "do", "does", "did",
    "how", "what", "why", "when", "where", "who", "which", "can", "could",
    "would", "should", "i", "me", "my", "you", "your", "it", "its", "this",
    "that", "help", "please", "explain", "tell", "about", "understand",
    "question", "need", "work", "out", "get", "got", "make", "find", "give",
}

def _normalise(text: str) -> str:
    return (text or "").lower().replace("_", " ").replace("–", " ").replace("-", " ")


def tokens(text: str) -> list[str]:
    """Lowercased significant single-word and bigram tokens, stopwords removed."""
    norm = _normalise(text)
    # Keep letters/digits/space only — strip all other punctuation and math symbols.
    norm = re.sub(r"[^a-z0-9 ]", " ", norm)
    words = [w for w in norm.split() if w not in _STOPWORDS and len(w) > 1]
    bigrams = [f"{words[i]} {words[i + 1]}" for i in range(len(words) - 1)]
    return words + bigrams


def _concept_tokens(pack: Any) -> dict[str, float]:
    """Weighted token set from a pack's concept titles + authored content.

    Concept titles are the most precise signal (weight 3.0), authored content
    text the next (weight 1.5).
    """
    weighted: dict[str, float] = {}
    for concept_id, content in (pack.concepts_content or {}).items():
        for t in tokens(concept_id):
            weighted[t] = max(weighted.get(t, 0.0), 3.0)
        body = " ".join(
            [
                content.explanation or "",
                content.verification_question or "",
                content.your_turn_question or "",
                content.worked_example or "",
            ]
        )
        for t in tokens(body):
            weighted[t] = max(weighted.get(t, 0.0), 1.5)
    return weighted


def _pack_index(pack: Any) -> dict[str, float]:
    """Aggregated weighted token index for one pack (subject/cluster/title/concepts)."""
    idx: dict[str, float] = {}

    def _add(seq: list[str], weight: float) -> None:
        for t in seq:
            idx[t] = max(idx.get(t, 0.0), weight)

    _add(tokens(pack.subject or ""), 0.5)
    _add(tokens(pack.cluster or ""), 2.0)
    _add(tokens(pack.title or ""), 1.0)
    # Boost every cluster-hint term for this pack's cluster.
    _add(list(CLUSTER_HINTS.get(pack.cluster, set())), 2.0)
    for concept_id in (pack.concepts or []):
        _add(tokens(concept_id), 3.0)
    for t, w in _concept_tokens(pack).items():
        idx[t] = max(idx.get(t, 0.0), w)
    return idx


def score_pack(question: str, pack: Any, index: dict[str, float] | None = None) -> float:
    """Sum of weighted term matches between the question and a pack index."""
    idx = index if index is not None else _pack_index(pack)
    score = 0.0
    for t in tokens(question):
        score += idx.get(t, 0.0)
    # Normalise by question length so a short, precise question still scores high
    # and a long vague one doesn't dominate by sheer token count.
    n = max(1, len(tokens(question)))
    return score / n


def best_concept(question: str, pack: Any) -> str:
    """Best-matching concept within a pack, else the first concept."""
    concepts: list[str] = list(pack.concepts or [])
    if not concepts:
        return ""
    if len(concepts) == 1:
        return concepts[0]
    q_tokens = set(tokens(question))
    best_id: str = concepts[0]
    best_score = -1.0
    for concept_id in concepts:
        content = pack.concepts_content.get(concept_id)
        body = " ".join(
            [
                concept_id,
                content.explanation if content else "",
                content.verification_question if content else "",
                content.your_turn_question if content else "",
            ]
        )
        s = sum(1.0 for t in tokens(body) if t in q_tokens)
        if s > best_score:
            best_id, best_score = concept_id, s
    return best_id


def heuristic_route(
    question: str,
    packs: list[Any],
    selected_ids: list[str],
) -> dict[str, Any] | None:
    """Rank packs by question match, preferring selected packs, and return a
    route dict if confidence is sufficient, else ``None`` (caller falls back to
    an LLM classifier).

    Returns ``{"pack_id", "concept_id", "score", "margin", "is_selected"}``.
    """
    selected = set(selected_ids)
    # Prefer ready packs so we never route a kid into a placeholder.
    candidates = [p for p in packs if getattr(p, "status", "") == "ready"]
    if not candidates:
        return None

    indices = {p.pack_id: _pack_index(p) for p in candidates}
    scored: list[tuple[float, Any]] = []
    for p in candidates:
        s = score_pack(question, p, indices[p.pack_id])
        # Strong prior on already-selected packs: a modest flat bonus so that,
        # when scores are close, the kid lands in *their* course rather than an
        # arbitrary same-topic pack from a different curriculum/level.
        if p.pack_id in selected:
            s += 0.35
        scored.append((s, p))
    scored.sort(key=lambda x: x[0], reverse=True)

    best_score, best_pack = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0.0

    # Low confidence → caller should try the LLM. Ambiguous (best barely ahead
    # of second) → also try the LLM for a tiebreak. A clear winner is trusted
    # even when its absolute score is modest, because a big margin means "this
    # pack is unambiguously the closest match".
    if best_score < 0.5:
        return None
    margin = best_score - second_score
    if margin < 0.2:
        return None

    return {
        "pack_id": best_pack.pack_id,
        "concept_id": best_concept(question, best_pack),
        "score": round(best_score, 3),
        "margin": round(margin, 3),
        "is_selected": best_pack.pack_id in selected,
    }
