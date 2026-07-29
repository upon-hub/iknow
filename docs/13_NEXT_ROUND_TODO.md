# iKnow — Next-Round To-Do List

**Date:** 2026-07-29
**Status:** Current, actionable punch list for the next round of developer work. Supersedes
the punch list in `docs/12_MVP_REALIGNMENT_AND_HANDOVER.md` §6 — that document's history and
rationale are still valid and worth reading once, but this file is the one to work off day to
day. Update the checkboxes here as items land; don't let this drift out of sync with `main`
the way `07_PROGRESS.md` did.

**What's already shipped (do not re-implement):**
- Chat/session/diagnostic guardrails: concept-id validation, prompt grounding on authored
  content, subject-scope refusal, placeholder-pack gating on all three entry points
  (`/api/chat/start`, `/api/session`, `/api/diagnostic/*`)
- Diagnostic assesses every concept in a pack (not just the first 3)
- Per-attempt `provider_name`/`model_name` logging on every grading path
- Full detail and verified code references: `docs/12_MVP_REALIGNMENT_AND_HANDOVER.md`

---

## P0 — do first, before inviting anyone new in

- [ ] **Author real content for the 3–5 curriculum packs the actual pilot households need.**
  This is still the single real bottleneck. 85 of 88 packs are empty skeletons (`TODO`
  placeholders); only `ncea_l1_physics_waves` has authored questions/hint ladders/worked
  examples. Pick the households' real subjects and write these properly — don't add more
  breadth.
- [ ] **Close the NZQA data-verification gate on at least one pack.** The one "real" pack's
  gold set is `source: rewritten-from-rubric` — not actual verified NZQA student answers.
  Get authoritative marking-schedule + graded exemplars in, run
  `services/marking_eval.py`, and confirm the trust gate (exact≥85%, κ≥0.80) passes on real
  data. This has been the open go/no-go gate since May — don't let it slip another round.
- [ ] **Replace the overloaded `source` field on `pack.yaml` with an explicit readiness flag**
  (e.g. `content_status: draft | ready | verified`). The current gate now checks actual
  content for a `TODO` marker (which is correct and tested), but the free-text `source` field
  is still inconsistent across packs and shouldn't be read programmatically anywhere else.
  Small, low-risk cleanup — do it while the packs are being touched for content authoring
  anyway.

## P1 — usability

- [ ] **Wire SMTP so the Saturday digest actually sends.** The renderer already exists
  (`services/digest.py`, `workers/digest_cron.py`) — nothing is ever delivered today. Any
  standard provider (Gmail/Postmark/SES) works; no new architecture needed.
- [ ] **Build the practice-question generation feature**, with a guardrail: generate against
  the concept's own `criteria` + `band_descriptors` + `exemplars` (mirror
  `services/marking.py`'s anchoring discipline), and validate the generated question stays
  inside the concept's own vocabulary before serving it. Never let generation run fully
  free-form — that reopens the wrong-subject/wrong-concept risk that was just closed.
- [ ] **Build the cheatsheet / downloadable-resource sidebar.** Nearly free: the data
  (`content.explanation`, `content.worked_example`, `content.source_ref`) already exists and
  already grounds the chat prompt. Render it as a card in the right sidebar; add a "download
  as PDF/markdown" action. No new authoring, no new infrastructure.

## P2 — efficiency (after P0/P1, not before)

- [ ] **Add prompt caching to the tutor system prompt.** None of the four LLM client classes
  (`llm/client.py`) use cache breakpoints today, so the full system prompt is billed on every
  chat turn. Structure: static rules + concept content first (byte-identical across turns),
  the small variable `memory_note` (last concept / next focus) last, to maximise cache hit
  rate. Matters more now that the prompt carries real concept content (P0 grounding fix).

## Explicitly not now

Billing/credits/Stripe, the credential-schema engine, the pathway/"doors-open" dashboard,
Next.js rewrite, more curriculum packs beyond the pilot households' real subjects. These are
real Phase-B/roadmap items, not what a friends-and-family round needs — adding them now
repeats the breadth-over-depth mistake documented in `docs/12` §2.

---

## Reference

- Full rationale, verified code line references, and the two rounds of fixes already applied:
  `docs/12_MVP_REALIGNMENT_AND_HANDOVER.md`
- Strategic value position / moat analysis: `docs/06_VALUE_VIABILITY_ASSESSMENT.md`
- Live build status vs. roadmap (pre-dates this handover; `docs/12`/`13` are more current on
  the guardrail/content-quality items): `docs/07_PROGRESS.md`
