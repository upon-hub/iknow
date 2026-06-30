"""Demo question bank — legacy fallback for packs without questions.yaml.

Phase A scope is a single concept cluster; this is just enough to drive a full
session in the demo. Real packs now carry their own question pools in
``questions.yaml`` (see ``CurriculumPack.questions``). These module-level dicts are
used only as a fallback when a pack does not define its own questions, so the
hardcoded Waves demo still works.
"""

from __future__ import annotations

from edututor_api.services.session_orchestrator import Phase

PHASE_QUESTIONS: dict[Phase, str] = {
    Phase.ANCHOR: "A water wave has frequency 2 Hz and wavelength 3 m. Calculate its speed.",
    Phase.STANDARD_PRACTICE: (
        "Explain why a water wave refracts (changes direction) when it slows down "
        "entering shallow water."
    ),
    Phase.TRANSFER_CHALLENGE: (
        "Use the law of reflection to explain how a periscope lets a submarine crew "
        "see over the surface."
    ),
}

# Sample answers the demo UI offers as one-click fillers, so a seller can show a
# strong run or a weak run on demand.
SAMPLE_ANSWERS: dict[Phase, dict[str, str]] = {
    Phase.ANCHOR: {
        "strong": "v = f λ = 2 × 3 = 6 m/s.",
        "weak": "I think the speed is about 2 because of the frequency.",
    },
    Phase.STANDARD_PRACTICE: {
        "strong": (
            "When the wave enters shallow water it slows down. The frequency is set by "
            "the source so it stays constant; therefore by v = f λ the wavelength gets "
            "shorter in proportion to the speed. Because one part of the wavefront slows "
            "before the other, the wave bends towards the normal."
        ),
        "weak": "It bends because the shallow water is heavier and the wind pushes it.",
    },
    Phase.TRANSFER_CHALLENGE: {
        "strong": (
            "Two mirrors are set at 45 degrees. Light hits the first at 45 degrees to the "
            "normal and reflects at 45 degrees (angle of incidence = angle of reflection), "
            "turning it 90 degrees downward; the second mirror does the same, so the light "
            "leaves horizontally into the viewer's eye and the image stays upright."
        ),
        "weak": "You just look in the mirror and see the top.",
    },
}
