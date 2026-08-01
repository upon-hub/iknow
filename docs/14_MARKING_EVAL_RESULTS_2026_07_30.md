# Marking Evaluation Results — 2026-07-30

Pack: `ncea_l1_physics_waves`
Provider: azure-foundry / gpt-5.4-nano (extract) / gpt-5.5 (grade)
Gold-set source: `reconstructed-from-rubric` (not verified NZQA exemplars)

| Metric | Value | Gate target |
|---|---|---|
| Exact agreement | 30.0% | ≥ 85% |
| Adjacent agreement | 100.0% | — |
| Quadratic weighted κ | 0.000 | ≥ 0.80 |
| Trust gate | **FAIL** | — |

Confusion: all 7 M/E items were predicted as A. This means the grader is not
separating Merit/Excellence from Achieved with the current rubric/exemplar
combination. Because the expected bands are reconstructed (not authoritative),
these numbers validate only that the mechanism runs; they do **not** prove the
pack is ready for real student assessment.

Pack: `ncea_l1_math_linear`

| Metric | Value | Gate target |
|---|---|---|
| Exact agreement | 40.0% | ≥ 85% |
| Adjacent agreement | 70.0% | — |
| Quadratic weighted κ | -0.027 | ≥ 0.80 |
| Trust gate | **FAIL** | — |

Pack: `cambridge_igcse_math_core`

| Metric | Value | Gate target |
|---|---|---|
| Exact agreement | 50.0% | ≥ 85% |
| Adjacent agreement | 80.0% | — |
| Quadratic weighted κ | 0.409 | ≥ 0.80 |
| Trust gate | **FAIL** | — |

## What this means

The P0 "close the NZQA data-verification gate" item is **not closed**. The
content is now authored and marked `content_status: ready`, but the trust gate
(exact ≥ 85%, κ ≥ 0.80 on verified data) cannot pass until:

1. The official NZQA marking schedule and graded exemplars are obtained for
   at least one pack (preferably `ncea_l1_physics_waves`).
2. Those exemplars are used to rewrite `gold_set.yaml` with `source: verified`.
3. `services/marking_eval.py` is re-run and the gate passes.

Do **not** adjust the gold-set expected bands to match the model's current
predictions — that would defeat the purpose of the gate.

## Immediate next step

Spawn the `curriculum-validator` subagent (per `CLAUDE.md`) to compare the
rubric, exemplars, and gold set against the authoritative NZQA source documents
for AS90935.
