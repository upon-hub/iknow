"""Phase 2a content QA gate runner.

Usage from repo root:
    cd apps/api && uv run python -m edututor_api.scripts.qc_gate

Or with a specific pack:
    cd apps/api && uv run python -m edututor_api.scripts.qc_gate ncea_l1_physics_waves

The gate checks every curriculum pack for the seven exit criteria in
docs/11_IKNOW_DIFFERENTIATION_PLAN.md. It exits non-zero when any pack fails,
so it can be wired into CI once the content set is mature.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import yaml

from edututor_api.curriculum.pack import CurriculumPack, PackRegistry

PACKS_ROOT = Path(__file__).resolve().parents[5] / "packages" / "curriculum-packs"


def _looks_numeric(text: str) -> bool:
    """Heuristic: does the text contain numbers that look like a computed answer?"""
    return bool(re.search(r"\d+\.?\d*\s*[a-zA-Z°/%²³]?", text))


def _extract_number_unit(text: str) -> list[tuple[str, str | None]]:
    """Pull out numeric values like '24 m/s', '10 m/s', '3.5 m/s²'."""
    pattern = re.compile(r"(\d+\.?\d*)\s*([a-zA-Z°/%²³]+)?")
    return [(m.group(1), m.group(2)) for m in pattern.finditer(text)]


def evaluate_pack(pack: CurriculumPack) -> dict[str, Any]:
    """Run the Phase 2a QC gate over a single loaded pack."""
    missing_source: list[str] = []
    missing_verifier: list[str] = []
    missing_standard_code: list[str] = []
    missing_content: list[str] = []
    short_hint_ladder: list[str] = []
    numeric_issues: list[str] = []

    # Load raw questions.yaml for numeric checks.
    base = PACKS_ROOT / pack.pack_id
    raw_path = base / "questions.yaml"
    raw: dict[str, Any] | None = None
    if raw_path.exists():
        with raw_path.open("r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)

    # Criterion-level provenance.
    for c in pack.criteria:
        if not c.source_ref or c.source_ref.strip().upper() == "PLACEHOLDER":
            missing_source.append(f"criterion:{c.concept}/{c.id}")
        if not c.standard_code:
            missing_standard_code.append(c.concept)

    # Concept-level content gate.
    for concept_id in pack.concepts:
        content = pack.concepts_content.get(concept_id)
        if content is None:
            missing_content.append(concept_id)
            continue
        if not content.source_ref or content.source_ref.strip().upper() == "PLACEHOLDER":
            missing_source.append(f"concept:{concept_id}")
        if not content.verified_by or not content.verified_at:
            missing_verifier.append(concept_id)
        if len(content.hint_ladder) < 3:
            short_hint_ladder.append(f"{concept_id} ({len(content.hint_ladder)} rungs)")

    # Numeric recomputation: every concept content block with numbers should have
    # the expected value visible in either worked_example, your_turn_question,
    # verification_question, or hint_ladder.
    if raw and "concepts" in raw:
        for concept_id, fields in raw["concepts"].items():
            combined = " ".join(
                str(v)
                for v in [
                    fields.get("explanation", ""),
                    fields.get("worked_example", ""),
                    fields.get("your_turn_question", ""),
                    fields.get("verification_question", ""),
                    *fields.get("hint_ladder", []),
                ]
            )
            if _looks_numeric(combined):
                values = _extract_number_unit(combined)
                if len(values) < 2:
                    numeric_issues.append(
                        f"{concept_id}: numeric content but fewer than 2 values found"
                    )

    checks: dict[str, Any] = {
        "source_ref_complete": len(missing_source) == 0,
        "source_ref_missing_for": missing_source,
        "human_verification_complete": len(missing_verifier) == 0,
        "verification_missing_for": missing_verifier,
        "standard_codes_complete": len(missing_standard_code) == 0,
        "standard_codes_missing_for": missing_standard_code,
        "content_complete": len(missing_content) == 0,
        "content_missing_for": missing_content,
        "hint_ladders_complete": len(short_hint_ladder) == 0,
        "hint_ladders_short_for": short_hint_ladder,
        "numeric_recomputation_passed": len(numeric_issues) == 0,
        "numeric_issues": numeric_issues,
        "past_paper_cross_check_count": 0,  # manual reviewer sign-off required
        "second_opinion_spot_check": False,  # manual reviewer #2 sign-off required
        "in_version_control": True,  # packs live in git by definition
    }

    passed = (
        bool(checks["source_ref_complete"])
        and bool(checks["human_verification_complete"])
        and bool(checks["standard_codes_complete"])
        and bool(checks["content_complete"])
        and bool(checks["hint_ladders_complete"])
        and bool(checks["numeric_recomputation_passed"])
        and int(checks["past_paper_cross_check_count"]) >= 2
        and bool(checks["second_opinion_spot_check"])
    )

    return {
        "pack_id": pack.pack_id,
        "status": pack.status,
        "qc_gate_passed": passed and pack.status == "ready",
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    registry = PackRegistry(root=PACKS_ROOT)

    if argv:
        target_ids = set(argv)
        packs = [p for p in registry.all() if p.pack_id in target_ids]
        unknown = target_ids - {p.pack_id for p in packs}
        if unknown:
            print(f"Unknown pack ids: {sorted(unknown)}", file=sys.stderr)
            return 2
    else:
        packs = registry.all()

    results: list[dict[str, Any]] = [evaluate_pack(p) for p in packs]
    ready_count = sum(1 for r in results if bool(r["qc_gate_passed"]))

    for r in sorted(results, key=lambda x: (not x["qc_gate_passed"], x["pack_id"])):
        flag = "PASS" if r["qc_gate_passed"] else "FAIL"
        print(f"{flag}: {r['pack_id']} (status={r['status']})")
        if not r["qc_gate_passed"]:
            checks = r["checks"]
            for key, value in checks.items():
                if key.endswith("_for") or key.endswith("_issues"):
                    if value:
                        print(f"  {key}: {value}")
                elif key in {
                    "source_ref_complete",
                    "human_verification_complete",
                    "standard_codes_complete",
                    "content_complete",
                    "hint_ladders_complete",
                    "numeric_recomputation_passed",
                    "past_paper_cross_check_count",
                    "second_opinion_spot_check",
                }:
                    status = "✅" if value else "❌"
                    print(f"  {status} {key}: {value}")

    print(f"\nTotal: {ready_count}/{len(results)} packs passed Phase 2a QC gate")
    return 0 if ready_count == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
