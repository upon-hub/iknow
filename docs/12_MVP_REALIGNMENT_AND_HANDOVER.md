# iKnow — MVP Realignment & Developer Handover

**Date:** 2026-07-29 (addendum added same day, re-verified against `main` after a follow-up
round of fixes)
**Status:** Review/decision-support document, produced from a live audit of the running
code and deployed app (iknow.co.nz) — not a rewrite of the roadmap. Everything below was
verified against actual files/line numbers, not assumed from earlier docs.
**Purpose:** Hand-off to a developer to correct and build on. Organised as: honest current
state → the one strategic misalignment that matters → a prioritised punch list → addendum
(pre-assessment/checkpoints, practice generation, cheatsheet sidebar, NotebookLM-style
restriction).

> **Update log:** §4 P0 guardrail items 1–4 and §6 item 7 landed on `main` in
> `4db0330 fix(iknow): P0 guardrails and P1 observability from MVP handover`, verified present
> and tested. A follow-up pass (same day) found and fixed three more bugs the first round
> didn't cover — see §7 "What the first round missed." Sections below are marked ✅ done /
> 🟡 open accordingly; nothing here should be re-implemented from scratch.

---

## 1. Current state (honest snapshot)

**Live and real today** (iknow.co.nz, Docker + Caddy + Cloudflare Tunnel):
- Auth: register/login, argon2 password hashing, JWT session cookies, parent/student roles
- Session engine: 3-hurdle mastery (Solve/Explain/Transfer), event-sourced, decay, diagnostic
  gap-map, chat-based practice with hint ladder, per-concept micro-lessons
- Parent side: dashboard, child linking, weekly rollup, digest renderer, vision upload
  (homework photo analysis)
- Course chooser UI spanning NCEA L1–L3, Cambridge IGCSE/AS/A-Level, IB MYP/SL/HL — 88
  curriculum packs, mixed-path selection

**Not real yet — this is the part that matters:**
- **85 of 88 curriculum packs are empty skeletons.** `source: PLACEHOLDER`, content fields
  literally read `'TODO: write a worked example'`. Only `ncea_l1_physics_waves` has authored
  content, and even its gold set is `source: rewritten-from-rubric` — not actual verified
  NZQA student answers. The "data is the real go/no-go gate" flag from `07_PROGRESS.md`
  (30 May) is **still unresolved on 29 July** — two months later.
- No email delivery (digest renders HTML/text but nothing is ever sent — no SMTP wired)
- No credits/billing (fine for now — not needed for a friends-and-family round)
- No credential-schema engine / pathway "doors-open" dashboard — the thing
  `06_VALUE_VIABILITY_ASSESSMENT.md` identifies as **the actual moat**. 0% built.

---

## 2. The one strategic misalignment that matters

Two months of build effort went into **breadth** (88 packs across three curricula and five
year levels, course-chooser polish, theming, vision upload) while the thing the project's own
value assessment calls the differentiator — verified marking data + the pathway/doors layer —
had **zero progress** since May.

For a friends-and-family round this is the wrong trade. Round one is maybe 3–6 households,
each doing 1–2 specific subjects. Nobody needs IB HL *and* Cambridge A-Level *and* NCEA L3
covered — they need the 3–5 packs their actual kids use to be **real**, not 88 packs where 85
are placeholders a real student could stumble into mid-session.

**Recommendation:** stop adding curriculum breadth. Spend the next cycle turning the real
pilot households' actual subjects into properly authored, data-verified packs, and hide/gate
everything else.

---

## 3. AI / LLM provider setup (verified, corrects earlier assumption)

- **What's actually deployed:** `docker-compose.yml` only wires `ANTHROPIC_API_KEY`,
  `AZURE_FOUNDRY_*`, and `LLM_PROVIDER` into the container — `OPENAI_API_KEY` is never passed
  through. `.env.example` ships `LLM_PROVIDER=azure` as the default. **Production is running
  on Azure Foundry as primary** (gpt-5.5 for chat/grading, gpt-5.4-nano for extraction and
  vision), not Anthropic.
- `OpenAIClient` exists in `llm/client.py` and is a fully valid code path, but it is
  **unreachable in the actual deployed container** today — there's no env wiring for it in
  compose. Worth deciding deliberately whether that's intentional or leftover from an
  experiment.
- **Per-attempt model/provider is not logged.** `AttemptEvent`
  (`models/domain/mastery.py`) has `student_id`, `concept_id`, `hurdle`, `band`,
  `schema_name`, `surface`, `session_id`, `timestamp` — no model/provider field. If you want
  to compare marking reliability across providers later (relevant since you're mid-experiment
  across three), add this field now before more ungrouped history accumulates.

---

## 4. Guardrail gaps — wrong-subject / wrong-concept risk

**Status: ✅ items 1–4 done (`4db0330`), item 5's original gate design was flawed — fixed in
the follow-up round, see §7.**

1. ~~`ChatStartRequest` has no `concept_id` field~~ — fixed: request now accepts `concept_id`,
   validated against `pack.concepts`, falls back to the first concept if omitted/invalid.
2. ~~`chat_turn` never validates `req.concept_id`~~ — fixed: invalid concept ids are now
   ignored server-side, falling back to the session's concept.
3. ~~The tutor system prompt doesn't ground on the pack's own authored content~~ — fixed:
   `_build_tutor_system_prompt` now injects `content.explanation`, `content.worked_example`,
   and `content.verification_question` into a "Concept material for this session" block the
   model is told to base its answers on.
4. ~~No explicit scope/refusal instruction~~ — fixed: the prompt now opens with *"You are only
   tutoring {subject} — {pack.title}... If the student asks about a different subject or a
   concept outside this pack, say so and suggest switching packs rather than answering."*
5. **Placeholder packs have no runtime gate — original design was wrong, now fixed (§7).** The
   first-round gate checked `pack.source == "PLACEHOLDER"` (exact string match). That field
   turned out to be an unreliable signal: `ib_myp_mathematics_linear` is fully authored (real
   questions, real sample answers, real exemplars) but tagged `source: placeholder`, while
   the one real-but-unverified pack is tagged `PLACEHOLDER_pending_NZQA_verification`. The
   original gate would have wrongly blocked the authored IB pack. Fixed by checking actual
   content for a literal `TODO` marker instead of the `source` field — see §7.1.

For contrast: `services/marking.py` already does this correctly — schema-parameterized
prompts, exemplar-anchored grading, conservative defaults ("if unclear, not_met"), forced JSON
output. That discipline is now also present in the chat/tutor path.

---

## 5. Token efficiency / cost (verified)

- **No prompt caching anywhere.** All four client classes in `llm/client.py`
  (Anthropic/OpenAI/Azure) pass `system` as a plain string on every call. Anthropic supports
  `cache_control` breakpoints on system blocks; OpenAI/Azure auto-cache repeated prefixes
  ≥1024 tokens. Since the tutor rules + pack/concept content are static across a session,
  full input-token price is being paid on every turn for content that hasn't changed. This
  matters more once the grounding fix above (§4) grows the system prompt.
  - Structure fix: put the static block (rules + concept content) **first and
    byte-identical** across turns; put the small variable `memory_note` (last concept / next
    focus) **last**, to maximise cache hit rate.
- **Model routing is already correctly cheap** — chat uses `model_chat` (Haiku-class)
  consistently; marking uses the cheap-extract/strong-grade two-call split
  (`services/marking.py`). Don't change this part.
- `compute_learner_state` replays the full event store on every chat turn
  (`main.py:778-782`) — not a token cost, but a compute/latency cost that grows with history.
  Not urgent at pilot scale; worth an incremental projection once event volume grows.

---

## 6. Prioritised developer punch list

**P0 — correctness / trust (do first, before inviting anyone new in)**
1. ✅ Gate placeholder packs out of live chat/session entirely — done, gate logic corrected
   in §7
2. ✅ Fix `ChatStartRequest`/`chat_start` to honour the student's selected concept
3. ✅ Validate `concept_id` against `pack.concepts` in `chat_turn`
4. ✅ Ground the tutor system prompt in `content.explanation` / `worked_example` /
   `verification_question`; explicit subject-scope refusal line added
5. 🟡 **Still open — the actual bottleneck.** Author real content (questions, hint ladders,
   worked examples) for the 3–5 packs the actual pilot households need; run the real NZQA
   marking-schedule verification gate on at least one pack (`services/marking_eval.py` —
   target exact≥85%, κ≥0.80 on real data, not the current `rewritten-from-rubric` placeholder
   gold set)

**P1 — usability**
6. 🟡 Wire SMTP so the Saturday digest actually sends (renderer already exists in
   `services/digest.py`) — still open
7. ✅ Add per-attempt model/provider field to `AttemptEvent` — done

**P2 — efficiency (do after P0/P1, not before)**
8. 🟡 Add prompt caching to the tutor system prompt structure — still open

**Explicitly not now:** billing/credits/Stripe, credential-schema engine, Next.js rewrite,
more curriculum packs. These are real Phase-B/roadmap items but are not what a friends-and-
family round needs, and adding them now repeats the breadth-over-depth mistake in §2.

---

## 7. What the first round missed (found + fixed in this follow-up pass)

Verified directly against `main` after pulling latest, not assumed. Three bugs the P0 commit
didn't cover, all now fixed and covered by new tests (`test_api_integration.py`), with the
full suite green (`74 passed`), ruff clean, mypy clean.

### 7.1 The placeholder gate's `source` check was itself wrong

`_is_placeholder_pack` originally did `pack.source.strip().lower() == "placeholder"`. Testing
this against every real pack surfaced a contradiction:
- `ib_myp_mathematics_linear` — `source: placeholder`, but its `questions.yaml` has real
  authored anchor/standard_practice/transfer_challenge questions with real strong/weak sample
  answers, plus real `exemplars.yaml` and `gold_set.yaml`. The exact-match gate would have
  **blocked a legitimately-usable pack** the moment it was applied to `/api/session`
  (confirmed by a pre-existing test, `test_session_with_ib_pack`, failing once the gate was
  extended there).
- `ncea_l1_physics_waves` (the one pack meant to stay open) has
  `source: PLACEHOLDER_pending_NZQA_verification` — not an exact match for `"placeholder"`,
  so it happened to slip through, but only by accident of string spelling.

**Fix:** stopped trusting the free-text `source` field entirely. `_is_placeholder_pack` now
scans the pack's actual authored text — phase `sample_answers` and per-concept
`explanation`/`worked_example` — for a literal `TODO` marker, which is what every truly-empty
skeleton pack contains and no authored pack does. This correctly blocks all 85 skeletons,
allows the real Waves pack, and allows `ib_myp_mathematics_linear` and any other
grading-ready-but-un-chat-annotated pack. Regression test added:
`test_placeholder_gate_does_not_block_authored_pack_with_placeholder_source_tag`.

**Takeaway for future packs:** don't rely on the `source` metadata string for anything
programmatic — it's freeform and inconsistently populated. If you need a machine-readable
readiness flag going forward, add an explicit `content_status: draft | ready | verified`
field to `pack.yaml` rather than overloading `source`.

### 7.2 The P0 gate was applied inconsistently across endpoints

The original commit only gated `/api/chat/start`. `/api/session` (the older 3-hurdle
endpoint) and both diagnostic endpoints (`GET`/`POST /api/diagnostic/{pack_id}`) had no gate
at all — a student could still start a graded session or run a diagnostic on an empty
skeleton pack through those paths. Fixed: the same `_is_placeholder_pack` gate is now applied
to `start_session`, `get_diagnostic`, and `submit_diagnostic`.

### 7.3 The diagnostic only ever assessed the first 3 concepts

`submit_diagnostic` did `concepts = pack.concepts[:3]` — regardless of how many concepts a
pack has, only the first 3 were ever graded. The real Waves pack has **5** concepts
(`wave_speed`, `refraction`, `reflection`, `diffraction`, `superposition`); the diagnostic was
silently never assessing the last 2. The `GET` endpoint (which returns probe questions) was
already using the full concept list, so the gap map returned by `POST` was inconsistent with
what the student was actually asked.

Fixing the slice exposed a second, related bug: `untouched_concepts` was computed as "concepts
not yet present in the `states` dict" — a leftover-after-slicing trick that only worked
because the old code deliberately left 2 concepts unprocessed. Once all 5 concepts are
processed in the main loop, that leftover list is structurally always empty, even for
concepts genuinely graded as `Untouched`. Fixed by computing `untouched_concepts` from the
actual state values (`states.get(c) == DisplayState.UNTOUCHED.value`) instead of dict
membership. Regression test:
`test_diagnostic_assesses_every_concept_not_just_first_three`.

### 7.4 Diagnostic attempts weren't tagged with provider/model

`submit_diagnostic`'s `AttemptEvent` was missing the `provider_name`/`model_name` fields added
in the P0 round — every other grading path (`/api/session`, `/api/chat/start`) populates them,
the diagnostic didn't. Fixed for consistency, so marking-reliability comparisons later aren't
missing the diagnostic-quiz data point.

---

## 8. Addendum — pre-assessment, checkpoints, practice generation, cheatsheet, NotebookLM

Answers to: *how do we pre-assess a student's level, track checkpoints so parent/student can
both check progress, add practice-question generation + a downloadable cheatsheet, and build
something like NotebookLM's "restrict to sources" behaviour?* All verified against current
code — more of this already exists than you might expect; don't rebuild it.

### 8.1 Pre-assessment / diagnostic — already built, now fixed

`GET /api/diagnostic/{pack_id}` + `POST /api/diagnostic/{pack_id}` already do real,
exemplar-anchored diagnostic marking (not a toy quiz) and return a gap map
(`concept_states`, `weak_concepts`, `untouched_concepts`, `next_focus`, `visual_score`). As of
§7.3 it now correctly assesses every concept in the pack, not just the first 3.

### 8.2 Checkpoints / records — event-sourced, don't build a second store

Nothing needs to "hold" session progress in a new table. The architecture is already
event-sourced correctly: every graded turn is an append-only `AttemptEvent`; `ConceptMastery`
and `LearnerState` (`models/domain/learner_state.py`) are **pure projections recomputed from
events on read** — never stored, never stale, never a second source of truth. Adding a
separate mutable "progress" table would violate the project's own append-only invariant.

**Spaced-retest checkpointing already exists** (`services/mastery_engine.py`): a concept only
reaches "Owned" if a retest ≥7 days after first exposure still scores Merit-level or better
(`RETEST_MIN_GAP_DAYS = 7`, `RETEST_MIN_COMPETENCE = 0.8`). That is the checkpoint mechanism —
real, not a placeholder.

**Parent + student self-check both already exist:**
- Parent: `/api/parent/{student_id}/rollup` + digest (categorical states only, never raw
  answers — matches the CLAUDE.md invariant).
- Student: the right-pane concept list in `index.html` already renders friendly categorical
  labels ("Got it" / "Getting there" / "Needs work") per concept — correctly never a raw
  score.

Nothing to build here beyond what already exists, other than closing the data-authoring gap
in §6 item 5.

### 8.3 Practice-question generation ("random topic for takeaway") — not built, needs a guardrail

Practice questions today are static: one canned question per concept, authored in pack YAML
(`content.your_turn_question`). There's no "generate a fresh variant" capability, and no
"demo" mode beyond ad-hoc chat.

**Important:** if the tutor is allowed to freely generate new practice questions, it
reintroduces the exact wrong-subject/wrong-concept risk closed in §4 — a freely-generated
question can drift off-syllabus or off-difficulty unless it's anchored. The safe pattern
mirrors `services/marking.py`'s own discipline: generate against the concept's `criteria` +
`band_descriptors` + `exemplars`, and validate that the generated question actually stays
inside the concept's own vocabulary/scope before serving it to the student. Never let
generation run fully free-form, the same way grading never runs fully free-form.

### 8.4 Cheatsheet / downloadable sidebar — not built, but nearly free

Nothing in `index.html` currently renders or exports a per-concept summary. But the exact data
a cheatsheet needs — `content.explanation`, `content.worked_example`, `content.source_ref` —
is the **same data** that now grounds the chat prompt (§4 fix). One data model, two surfaces:
render it as a card in the right sidebar, add a "download as PDF/markdown" action. No new
authoring, no new infrastructure — just a new view over data that already exists and is
already being kept in sync with what the tutor teaches from.

### 8.5 NotebookLM-style "restrict and narrow down"

What's being asked for — restrict the tutor to a specific, narrow source and refuse anything
outside it — **is** NotebookLM's core mechanic: answer only from the provided source material,
cite back to it, refuse beyond it. It does **not** require NotebookLM's infrastructure
(embeddings, chunking, vector search) to get the same behaviour here, because a single
concept's authored YAML content is small enough to fit entirely in the prompt. The §4 fix
(inject `explanation`/`worked_example`/`verification_question` + the explicit "only tutoring
{subject} — {pack.title}" refusal line) **is** the right-sized version of NotebookLM
restriction for Phase A — already shipped, not a future item.

Real embeddings/RAG only becomes necessary if either (a) packs grow too large for a whole
concept to fit in context, or (b) actual user-uploaded notes/textbook ingestion gets built —
which is explicitly Phase B per CLAUDE.md, not now. Building a vector DB today to imitate
NotebookLM would repeat the same breadth-over-depth mistake flagged in §2.
