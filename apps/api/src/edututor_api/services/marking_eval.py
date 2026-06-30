"""Marking reliability evaluation.

Runs the pipeline over a human-graded gold set and computes ordinal-agreement
metrics. The headline statistic is **quadratic weighted kappa (QWK)** — the standard
measure of agreement on an ordinal scale (used for automated essay/grade scoring),
because it (a) corrects for chance agreement and (b) penalises gross disagreements
far more than adjacent ones. Exact agreement alone is misleading.

CLI:  uv run python -m edututor_api.services.marking_eval ncea_l1_physics_waves
"""

from __future__ import annotations

import asyncio
import sys

from edututor_api.config import settings
from edututor_api.curriculum.pack import CurriculumPack, load_pack
from edututor_api.llm.client import AnthropicClient, LLMClient
from edututor_api.models.domain.marking import (
    EvalReport,
    GoldItem,
    GradeBandDefinition,
    GradedItem,
)
from edututor_api.services.marking import mark_answer


def quadratic_weighted_kappa(
    pairs: list[tuple[int, int]], *, num_bands: int
) -> float:
    """QWK over (expected, predicted) ordinal pairs. Returns 1.0 for perfect
    agreement, 0.0 for chance-level, negative for systematic disagreement."""
    n = len(pairs)
    if n == 0:
        return 0.0
    k = num_bands
    max_dist = k - 1
    if max_dist <= 0:
        return 1.0
    observed = [[0.0] * k for _ in range(k)]
    exp_marg = [0.0] * k
    pred_marg = [0.0] * k
    for exp, pred in pairs:
        observed[exp][pred] += 1.0
        exp_marg[exp] += 1.0
        pred_marg[pred] += 1.0

    num = 0.0
    den = 0.0
    for i in range(k):
        for j in range(k):
            w = ((i - j) ** 2) / (max_dist**2)
            expected = exp_marg[i] * pred_marg[j] / n
            num += w * observed[i][j]
            den += w * expected
    if den == 0.0:  # no disagreement possible (degenerate marginals) -> perfect
        return 1.0
    return 1.0 - num / den


def compute_report(
    graded: list[GradedItem], *, any_placeholder: bool, band_def: GradeBandDefinition
) -> EvalReport:
    pairs = [(g.item.expected_band, g.predicted.band) for g in graded]
    n = len(pairs)
    exact = sum(1 for e, p in pairs if e == p) / n if n else 0.0
    adjacent = sum(1 for e, p in pairs if abs(e - p) <= 1) / n if n else 0.0

    codes = band_def.codes()
    confusion: dict[str, dict[str, int]] = {
        band_def.code_of(i): {band_def.code_of(j): 0 for j in band_def.ordinals()}
        for i in band_def.ordinals()
    }
    for e, p in pairs:
        confusion[band_def.code_of(e)][band_def.code_of(p)] += 1

    per_band_recall: dict[str, float] = {}
    for ordinal in band_def.ordinals():
        total = sum(1 for e, _ in pairs if e == ordinal)
        hit = sum(1 for e, p in pairs if e == ordinal and p == ordinal)
        per_band_recall[band_def.code_of(ordinal)] = (hit / total) if total else float("nan")

    return EvalReport(
        n=n,
        exact_agreement=exact,
        adjacent_agreement=adjacent,
        quadratic_weighted_kappa=quadratic_weighted_kappa(pairs, num_bands=band_def.num_bands),
        confusion=confusion,
        per_band_recall=per_band_recall,
        placeholder_warning=any_placeholder,
    )


async def grade_gold_set(
    pack: CurriculumPack, *, llm: LLMClient, model_extract: str, model_grade: str
) -> list[GradedItem]:
    async def grade_one(item: GoldItem) -> GradedItem:
        predicted = await mark_answer(
            question=item.question,
            student_answer=item.student_answer,
            criteria=pack.criteria_for(item.concept),
            band_descriptors=pack.band_descriptors,
            exemplars=pack.exemplars_for(item.concept),
            llm=llm,
            model_extract=model_extract,
            model_grade=model_grade,
            band_def=pack.band_definition,
            schema_name=pack.credential_schema,
        )
        return GradedItem(item=item, predicted=predicted)

    return await asyncio.gather(*(grade_one(item) for item in pack.gold_set))


async def run_eval(
    pack_id: str, *, llm: LLMClient, model_extract: str, model_grade: str
) -> tuple[EvalReport, list[GradedItem]]:
    pack = load_pack(pack_id)
    graded = await grade_gold_set(
        pack, llm=llm, model_extract=model_extract, model_grade=model_grade
    )
    any_placeholder = any(g.item.source != "verified" for g in graded)
    return (
        compute_report(graded, any_placeholder=any_placeholder, band_def=pack.band_definition),
        graded,
    )


def _render(report: EvalReport, graded: list[GradedItem], band_def: GradeBandDefinition) -> str:
    codes = band_def.codes()
    lines = [
        "=" * 64,
        "MARKING RELIABILITY REPORT",
        "=" * 64,
        f"  n items............... {report.n}",
        f"  exact agreement....... {report.exact_agreement:.1%}",
        f"  adjacent (within 1)... {report.adjacent_agreement:.1%}",
        f"  quadratic wtd kappa... {report.quadratic_weighted_kappa:.3f}",
        "",
        "  per-band recall:",
    ]
    for code, recall in report.per_band_recall.items():
        shown = "n/a" if recall != recall else f"{recall:.1%}"  # NaN check
        lines.append(f"    {code}: {shown}")
    header = "      " + "".join(f"{c:>5}" for c in codes)
    lines += ["", "  confusion (rows=expected, cols=predicted):", header]
    for e_code in codes:
        row = report.confusion.get(e_code, {})
        cells = "".join(f"{row.get(c, 0):>5}" for c in codes)
        lines.append(f"   {e_code}{cells}")
    lines.append("")
    misses = [g for g in graded if g.item.expected_band != g.predicted.band]
    if misses:
        lines.append(f"  disagreements ({len(misses)}):")
        for g in misses:
            lines.append(
                f"    {g.item.id}: expected {band_def.code_of(g.item.expected_band)} "
                f"got {band_def.code_of(g.predicted.band)} (conf {g.predicted.confidence:.2f})"
            )
    lines.append("")
    gate = "PASS" if report.passes() else "FAIL"
    lines.append(f"  TRUST GATE (exact>=85% AND kappa>=0.80): {gate}")
    if report.placeholder_warning:
        lines += [
            "",
            "  *** WARNING: gold set contains PLACEHOLDER gradings. ***",
            "  These numbers validate the MECHANISM only. Replace expected_band values",
            "  with authoritative marking-schedule gradings before trusting them,",
            "  then re-run. (Spawn the curriculum-validator subagent to verify.)",
        ]
    lines.append("=" * 64)
    return "\n".join(lines)


def main() -> int:
    pack_id = sys.argv[1] if len(sys.argv) > 1 else "ncea_l1_physics_waves"
    if not settings.anthropic_api_key:
        print(
            "ANTHROPIC_API_KEY not set. This runs the REAL marking pipeline against Claude.\n"
            "Set it in apps/api/.env (see .env.example), then re-run:\n"
            f"  uv run python -m edututor_api.services.marking_eval {pack_id}",
            file=sys.stderr,
        )
        return 2
    pack = load_pack(pack_id)
    llm = AnthropicClient(
        settings.anthropic_api_key,
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
    )
    report, graded = asyncio.run(
        run_eval(
            pack_id,
            llm=llm,
            model_extract=settings.model_extract,
            model_grade=settings.model_grade,
        )
    )
    print(_render(report, graded, pack.band_definition))
    return 0 if report.passes() else 1


if __name__ == "__main__":
    raise SystemExit(main())
