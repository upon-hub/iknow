"""Marking reliability evaluation.

Runs the pipeline over a human-graded gold set and computes ordinal-agreement
metrics. The headline statistic is **quadratic weighted kappa (QWK)** — the standard
measure of agreement on an ordinal scale (used for automated essay/grade scoring),
because it (a) corrects for chance agreement and (b) penalises gross disagreements
(N-vs-E) far more than adjacent ones (M-vs-E). Exact agreement alone is misleading.

CLI:  uv run python -m edututor_api.services.marking_eval ncea_l1_physics_waves
"""

from __future__ import annotations

import asyncio
import sys

from edututor_api.config import settings
from edututor_api.curriculum.pack import CurriculumPack, load_pack
from edututor_api.llm.client import AnthropicClient, LLMClient
from edututor_api.models.domain.marking import EvalReport, GoldItem, GradeBand, GradedItem
from edututor_api.services.marking import mark_answer

_BANDS = list(GradeBand)
_MAX_DIST = len(_BANDS) - 1  # 3


def quadratic_weighted_kappa(pairs: list[tuple[GradeBand, GradeBand]]) -> float:
    """QWK over (expected, predicted) pairs. Returns 1.0 for perfect agreement,
    0.0 for chance-level, negative for systematic disagreement."""
    n = len(pairs)
    if n == 0:
        return 0.0
    k = len(_BANDS)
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
            w = ((i - j) ** 2) / (_MAX_DIST**2)
            expected = exp_marg[i] * pred_marg[j] / n
            num += w * observed[i][j]
            den += w * expected
    if den == 0.0:  # no disagreement possible (degenerate marginals) -> perfect
        return 1.0
    return 1.0 - num / den


def compute_report(graded: list[GradedItem], *, any_placeholder: bool) -> EvalReport:
    pairs = [(g.item.expected_band, g.predicted.band) for g in graded]
    n = len(pairs)
    exact = sum(1 for e, p in pairs if e == p) / n if n else 0.0
    adjacent = sum(1 for e, p in pairs if abs(int(e) - int(p)) <= 1) / n if n else 0.0

    confusion: dict[str, dict[str, int]] = {
        e.code: {p.code: 0 for p in _BANDS} for e in _BANDS
    }
    for e, p in pairs:
        confusion[e.code][p.code] += 1

    per_band_recall: dict[str, float] = {}
    for band in _BANDS:
        total = sum(1 for e, _ in pairs if e == band)
        hit = sum(1 for e, p in pairs if e == band and p == band)
        per_band_recall[band.code] = (hit / total) if total else float("nan")

    return EvalReport(
        n=n,
        exact_agreement=exact,
        adjacent_agreement=adjacent,
        quadratic_weighted_kappa=quadratic_weighted_kappa(pairs),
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
    return compute_report(graded, any_placeholder=any_placeholder), graded


def _render(report: EvalReport, graded: list[GradedItem]) -> str:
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
    lines += ["", "  confusion (rows=expected, cols=predicted):", "      N    A    M    E"]
    for e_code, row in report.confusion.items():
        cells = "".join(f"{row[c]:>5}" for c in ("N", "A", "M", "E"))
        lines.append(f"   {e_code}{cells}")
    lines.append("")
    misses = [g for g in graded if g.item.expected_band != g.predicted.band]
    if misses:
        lines.append(f"  disagreements ({len(misses)}):")
        for g in misses:
            lines.append(
                f"    {g.item.id}: expected {g.item.expected_band.code} "
                f"got {g.predicted.band.code} (conf {g.predicted.confidence:.2f})"
            )
    lines.append("")
    gate = "PASS" if report.passes() else "FAIL"
    lines.append(f"  TRUST GATE (exact>=85% AND kappa>=0.80): {gate}")
    if report.placeholder_warning:
        lines += [
            "",
            "  *** WARNING: gold set contains PLACEHOLDER gradings. ***",
            "  These numbers validate the MECHANISM only. Replace expected_band values",
            "  with authoritative NZQA marking-schedule gradings before trusting them,",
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
    print(_render(report, graded))
    return 0 if report.passes() else 1


if __name__ == "__main__":
    raise SystemExit(main())
