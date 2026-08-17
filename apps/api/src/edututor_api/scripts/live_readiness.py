"""Live-readiness report for curriculum packs.

This is the check that maps 1:1 to the live site's "This topic isn't ready yet"
message. Unlike the Phase 2a QC gate (which conflates automated checks with
manual sign-off and always reports FAIL on the manual fields), this reports the
single thing that actually blocks students: whether ``_is_placeholder_pack``
returns False, i.e. ``status == "ready"`` and no ``TODO`` markers in authored
content.

Usage from repo root:
    cd apps/api && uv run python -m edututor_api.scripts.live_readiness

Exits non-zero if any pack is not live-ready, so it can be wired into CI or a
cron watchdog.
"""

from __future__ import annotations

import sys
from pathlib import Path

from edututor_api.curriculum.pack import CurriculumPack, PackRegistry

PACKS_ROOT = Path(__file__).resolve().parents[5] / "packages" / "curriculum-packs"


def _has_todo(pack: CurriculumPack) -> bool:
    """Mirror the TODO scan in main._is_placeholder_pack without importing main."""
    texts: list[str] = []
    for phase_q in (
        pack.questions.anchor,
        pack.questions.standard_practice,
        pack.questions.transfer_challenge,
    ):
        if phase_q:
            texts.extend(phase_q.sample_answers.values())
    for content in pack.concepts_content.values():
        texts.append(content.explanation)
        texts.append(content.worked_example)
    return any("TODO" in text for text in texts if text)


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    registry = PackRegistry(root=PACKS_ROOT)
    packs = registry.all()

    not_ready: list[str] = []
    for pack in packs:
        status = pack.status
        has_todo = _has_todo(pack)
        live_ready = status == "ready" and not has_todo
        if not live_ready:
            reasons = []
            if status != "ready":
                reasons.append(f"status={status}")
            if has_todo:
                reasons.append("TODO markers in authored content")
            not_ready.append(f"{pack.pack_id} ({', '.join(reasons)})")

    print(f"Live-readiness: {len(packs) - len(not_ready)}/{len(packs)} packs live-ready")
    if not_ready:
        print("Not live-ready:")
        for line in not_ready:
            print(f"  - {line}")
        return 1
    print("All packs live-ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
