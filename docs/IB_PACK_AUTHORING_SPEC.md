# IB Curriculum Pack Authoring Spec

## Goal
Author complete, syllabus-grounded IB curriculum packs. Each pack needs 5 files:
pack.yaml, rubric.yaml, questions.yaml, exemplars.yaml, gold_set.yaml.

## Reference template (NCEA, complete+validated)
`packages/curriculum-packs/ncea_l2_math_algebra/` — copy its STRUCTURE exactly,
but use the IB band schema (below).

## Source material
IB subject guides are paywalled (ibo.org returns 403 to direct downloads), so
there is no local `data/ib/` corpus. Author from the publicly-documented IB
syllabus structure, which is stable and well-known:

- IB DP Mathematics: Analysis & Approaches (AA) and Applications & Interpretation (AI).
  SL topics: number & algebra, functions, geometry & trigonometry, statistics &
  probability, calculus. HL adds AHL (additional higher level) depth.
- IB DP Physics: Topic 1 Measurements & uncertainties, 2 Mechanics, 3 Thermal,
  4 Waves, 5 Electricity & magnetism, 6 Circular motion & gravitation, 7 Atomic/
  nuclear/particle, 8 Energy production, 9 Wave phenomena (HL), 10 Fields (HL),
  11 EM induction (HL), 12 Quantum & nuclear (HL).
- IB DP Biology/Chemistry: standard SL/HL topic structure.
- IB MYP (Middle Years Programme): criterion-based (A Knowing & understanding,
  B Investigating, C Communicating, D Applying mathematics in real-life contexts).

Every concept must map to a real IB topic (e.g. "AA SL 1.1", "Physics Topic 2
Mechanics"). Do NOT invent topics. Cite the topic number in source_ref.

## IB band schema (DIFFERENT from NCEA and Cambridge)
- credential_schema: ib_v2024
- Bands (ordinal 0-6): 1, 2, 3, 4, 5, 6, 7
- band_descriptors keys: '1' through '7' (quoted, since YAML would otherwise
  parse them as integers)
- exemplars.yaml `band:` values: '1'..'7' (quoted strings)
- gold_set.yaml `expected_band:` values: '1'..'7' (quoted strings)
- rubric.yaml criteria still use achieved/merit/excellence fields as GENERIC
  descriptors (achieved = band 3-4, merit = band 5-6, excellence = band 7)

## File format requirements (same as NCEA spec, with IB bands)
- pack.yaml: pack_id, schema_version: 2, credential_schema: ib_v2024, subject,
  level (myp | sl | hl), cluster, title, description, source, license,
  last_updated: '2026-09-10', band_descriptors ('1'..'7'), status: ready
- rubric.yaml: criteria with {id, concept, description, achieved, merit,
  excellence, standard_code, source_ref}. standard_code = IB topic reference
  (e.g. "AA-SL-1.1", "PHY-T2"). source_ref cites the IB topic.
- questions.yaml: phases (anchor/standard_practice/transfer_challenge) +
  concepts (explanation, worked_example, your_turn_question,
  verification_question, hint_ladder 4 rungs, source_ref, standard_code,
  verified_by: iknow-qc-phase-2a, verified_at: '2026-09-10T00:00:00+00:00')
- exemplars.yaml: {id, concept, band ('1'..'7'), question, answer}
- gold_set.yaml: {id, concept, question, student_answer, expected_band
  ('1'..'7'), source}

## CRITICAL YAML pitfalls
1. hint_ladder lines with a colon `:` MUST be single-quoted.
2. Lines starting `- ` with `: ` become dicts — quote them.
3. Use `>-` folded scalars for multi-line text.
4. Band codes '1'..'7' MUST be quoted strings in band_descriptors, exemplars,
   and gold_set (unquoted they become integers and fail the loader).

## Difficulty calibration
IB grade bands: 1-2 = minimal, 3-4 = basic understanding, 5-6 = good
application, 7 = sophisticated synthesis. Match this:
- anchor = band 3-4 (straightforward, single concept)
- standard_practice = band 5-6 (multi-step, relational)
- transfer_challenge = band 7 (extended-abstract, unfamiliar context)
SL = standard level (foundation), HL = higher level (deeper, more abstract).

## Validation
```
cd /opt/data/iknow/apps/api && uv run python -c "from edututor_api.curriculum.pack import load_pack; p=load_pack('<pack_id>'); print('OK', p.pack_id, 'criteria=', len(p.criteria), 'exemplars=', len(p.exemplars), 'gold=', len(p.gold_set), 'concepts=', len(p.concepts))"
```
Must print OK with criteria>=5, exemplars>=10, gold>=10, concepts>=5.
