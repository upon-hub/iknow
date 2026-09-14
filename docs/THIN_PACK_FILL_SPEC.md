# Thin Pack Fill Spec — Author complete curriculum content for skeleton packs

## Objective
Every curriculum pack must be a REAL, complete teaching unit, not a skeleton.
A "thin" pack has only 1 concept, 2 criteria, 2 exemplars, 2 gold items.
This spec tells you exactly how to fill one to completion.

## Completion bar (loader must print all five >= targets)
```
cd /opt/data/iknow/apps/api && uv run python -c "from edututor_api.curriculum.pack import load_pack; p=load_pack('<PACK_ID>'); print('OK', p.pack_id, 'criteria=', len(p.criteria), 'exemplars=', len(p.exemplars), 'gold=', len(p.gold_set), 'concepts=', len(p.concepts))"
```
Must print: criteria>=5, exemplars>=10, gold>=10, concepts>=5.
(Concepts = distinct concept ids in rubric.yaml criteria.)

## Reference template (COPY ITS STRUCTURE, swap content + band schema)
- NCEA:  packages/curriculum-packs/ncea_l1_math_algebra/
- Cambridge: packages/curriculum-packs/cambridge_as_math_algebra/
- IB:      packages/curriculum-packs/ib_myp_math_algebra/

## Three band schemas (do NOT mix)
- NCEA (ncea_v2024): bands N/A/M/E (also band codes N, A, M, E).
- Cambridge (cambridge_v2024): bands E/D/C/B/A/A*.
- IB (ib_v2024): bands '1'..'7' (ALWAYS single-quoted strings in band_descriptors,
  exemplars `band:`, gold_set `expected_band:`).

## The 5 files and what "complete" means

### 1. pack.yaml — already exists and is mostly fine. DO NOT regenerate from scratch.
Only ensure `band_descriptors` has ALL bands for the schema (see above).
If a band key is missing, add it with a 1-2 sentence descriptor.

### 2. rubric.yaml — EXPAND from 2 to 5-6 criteria.
Each criterion = one distinct concept (topic). Fields:
- id, concept (short snake_case id), description,
- achieved / merit / excellence (these are GENERIC descriptors; for IB the spec says
  achieved = band 3-4, merit = 5-6, excellence = 7),
- standard_code, source_ref.
The concept ids here MUST match the concept keys in questions.yaml and the
`concept:` values in exemplars.yaml / gold_set.yaml. Use 5-6 real topics for the
subject+level. Example topics for math algebra: linear_equations, quadratic_sequences,
simultaneous_equations, index_laws, geometry_algebra (see ncea_l1_math_algebra).

### 3. questions.yaml — EXPAND the `concepts:` block to 5-6 concepts.
Keep the existing `phases:` block (anchor/standard_practice/transfer_challenge).
Each concept entry needs ALL of:
explanation, worked_example, your_turn_question, verification_question,
hint_ladder (4 rungs), source_ref, standard_code,
verified_by: iknow-qc-phase-2a, verified_at: '2026-09-10T00:00:00+00:00'.
Difficulty must climb: anchor = straightforward (band 3-4 / C-D / Achieved),
standard_practice = multi-step (band 5-6 / B / Merit),
transfer_challenge = extended-abstract (band 7 / A-A* / Excellence).
This is the WHOLE POINT — students said "too easy", so every question must be a
real multi-step reasoning task, never a single-step plug-in.

### 4. exemplars.yaml — EXPAND from 2 to >=10.
List of {id, concept, band, question, answer}. ~2 per concept, spanning all bands.
`band` must be a valid code for the schema. Answers must be fully worked.

### 5. gold_set.yaml — EXPAND from 2 to >=10.
List of {id, concept, question, student_answer, expected_band, source}.
`expected_band` must be a valid code for the schema. Include at least one
low-band and one top-band item so the grader is calibrated across the range.
`source` = the syllabus/exam reference (honest: cite real syllabus section numbers).

## CRITICAL YAML pitfalls (these caused the current breakage)
1. hint_ladder lines containing a colon `:` MUST be single-quoted.
2. Any line starting `- ` that contains `: ` (colon+space) becomes a dict — quote it.
3. Use `>-` folded scalars for multi-line text.
4. IB band codes '1'..'7' MUST be quoted strings (unquoted → int → loader fails).
5. Never leave an unquoted `&` in a scalar (YAML anchor). Never use `\'` escapes
   inside a single-quoted scalar — use double quotes instead.
6. After writing, ALWAYS run the loader command above and confirm OK.

## Source material (authoritative references — cite these, don't invent)
- NCEA: data/nzqa/<standard>/ has real exam papers (*-exm-2024.txt) and assessment
  schedules (*-ass-2024.txt). Ground content in the real exam questions.
- Cambridge IGCSE: data/cambridge/0580_math_igcse.txt, 0625_physics_igcse.txt,
  0620_chemistry_igcse.txt, 0610_biology_igcse.txt (official syllabi).
- Cambridge A/AS: data/cambridge/9709_math_alevel.txt, 9702_physics_alevel.txt,
  9701_chemistry_alevel.txt, 9700_biology_alevel.txt (official syllabi).
  Cite syllabus section numbers (e.g. 9709-P1-1.1).
- IB: NO local corpus (ibo.org blocks downloads). Author from the stable,
  publicly-documented IB syllabus structure. Use topic numbers like AA-SL-1.1,
  Physics Topic 2 (Mechanics), MYP criterion A/B/C/D. Mark source_ref as
  "iKnow generated content pending official verification".

## Difficulty calibration (the reason for this whole effort)
Old skeletons were single-step plug-ins ("too easy"). Real exams demand:
anchor = single-concept recall, standard_practice = multi-step relational,
transfer_challenge = extended-abstract / unfamiliar context.
Every pack must contain genuine multi-step problems at the higher phases.
