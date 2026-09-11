# Curriculum Pack Authoring Spec (NCEA L2/L3)

## Goal
Author complete, exam-calibrated curriculum packs. Each pack needs 5 files:
pack.yaml, rubric.yaml, questions.yaml, exemplars.yaml, gold_set.yaml.

## Reference template (already complete & validated)
`packages/curriculum-packs/ncea_l2_math_algebra/` — copy its structure exactly.

## Source material (authoritative past papers + assessment schedules)
`data/nzqa/<standard>/` contains:
- `<standard>-exm-2024.txt` — the exam paper (questions)
- `<standard>-ass-2024.txt` — the assessment schedule (marking + cut scores)
- `<standard>-exp-2024-*.txt` — exemplars (achievement/merit/excellence)
Read these FIRST. Every question, exemplar, and gold item must be grounded in
the real exam content. Do NOT invent topics not in the exam.

## File format requirements

### pack.yaml
- pack_id, schema_version: 2, credential_schema: ncea_v2024
- subject, level (l2 or l3), cluster, title, description, source, license
- last_updated: '2026-09-10'
- band_descriptors: N/A/M/E with the exact cut scores from the assessment schedule
- status: ready

### rubric.yaml
- criteria: list of {id, concept, description, achieved, merit, excellence,
  standard_code, source_ref}
- standard_code format: AS<code>-<n> (e.g. AS91262-1)
- source_ref must cite the real exam question (e.g. "NZQA AS91262 2024 exam, Question One (a)")

### questions.yaml
- phases: anchor, standard_practice, transfer_challenge (each with question +
  sample_answers.strong/weak)
- concepts: one entry per concept with explanation, worked_example,
  your_turn_question, verification_question, hint_ladder (4 rungs), source_ref,
  standard_code, verified_by: iknow-qc-phase-2a, verified_at: '2026-09-10T00:00:00+00:00'

### exemplars.yaml
- exemplars: list of {id, concept, band (A/M/E), question, answer}
- Aim for ~2 per concept, spanning A/M/E bands

### gold_set.yaml
- gold_set: list of {id, concept, question, student_answer, expected_band, source}
- ~10 items, spanning N/A/M/E bands (include at least one N and one A)

## CRITICAL YAML pitfalls (will cause validation failure)
1. Any hint_ladder line containing a colon `:` MUST be single-quoted:
   `- 'Interpret the sign: positive = two real roots.'`
2. Any line starting with `- ` that contains `: ` (colon-space) becomes a dict.
   Quote it.
3. Use `>-` folded scalars for multi-line text (question, answer, explanation).

## Validation (run after authoring)
```
cd /opt/data/iknow/apps/api && uv run python -c "from edututor_api.curriculum.pack import load_pack; p=load_pack('<pack_id>'); print('OK', p.pack_id, 'criteria=', len(p.criteria), 'exemplars=', len(p.exemplars), 'gold=', len(p.gold_set), 'concepts=', len(p.concepts))"
```
Must print OK with criteria>=5, exemplars>=10, gold>=10, concepts>=5.

## Difficulty calibration (the whole point)
The old skeletons were "too easy" (single-step plug-ins). The real exams demand
multi-step, relational, extended-abstract reasoning. Match the exam's actual
difficulty: anchor = straightforward Achieved-level, standard_practice =
relational Merit-level, transfer_challenge = extended-abstract Excellence-level.
