# iKnow — MVP Realignment & Developer Handover

**Date:** 2026-07-29
**Status:** Review/decision-support document, produced from a live audit of the running
code and deployed app (iknow.co.nz) — not a rewrite of the roadmap. Everything below was
verified against actual files/line numbers, not assumed from earlier docs.
**Purpose:** Hand-off to a developer to correct and build on. Organised as: honest current
state → the one strategic misalignment that matters → a prioritised punch list.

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

## 4. Guardrail gaps — wrong-subject / wrong-concept risk (verified against code)

1. **`ChatStartRequest` has no `concept_id` field** (`main.py:182-183`). `chat_start` always
   hardcodes `concept_id = pack.concepts[0]` (`main.py:740`) — whatever the student clicked in
   the UI, the session opens on the *first* concept in the pack, not the one selected.
2. **`chat_turn` never validates `req.concept_id` against the pack**
   (`main.py:776`: `concept_id = req.concept_id or session.concept_id`). Any string can be
   passed with no check it's a member of `pack.concepts`.
3. **The tutor system prompt doesn't ground on the pack's own authored content.**
   `_build_tutor_system_prompt` (`main.py:320-366`) injects `content.hint_ladder` and
   `content.source_ref`, but **never** `content.explanation`, `content.worked_example`, or
   `content.verification_question` — even though `ConceptContent`
   (`models/domain/concept_content.py`) already models all of these. The model is given a
   concept *title* and asked to teach it from its own general knowledge, not from the curated
   pack material. This is the actual mechanism behind "explains the wrong concept."
4. **No explicit scope/refusal instruction exists.** Nothing in the prompt tells the model
   "don't answer questions outside this subject." (Contrast with Koji, praised in `docs/06`
   for refusing to leave its own lesson content.)
5. **Placeholder packs have no runtime gate.** 85/88 packs have `source: PLACEHOLDER` and
   `TODO` content. Nothing stops a chat session opening on one of these — the model just
   improvises the "explanation" from scratch with the same confident tone as the one real pack.

For contrast: `services/marking.py` already does this correctly — schema-parameterized
prompts, exemplar-anchored grading, conservative defaults ("if unclear, not_met"), forced JSON
output. That discipline was never carried over to the chat/tutor path.

### Fixes, in priority order
- Add `concept_id: str | None` to `ChatStartRequest`; validate against `pack.concepts`
  server-side (fallback to first only if omitted/invalid)
- Validate `req.concept_id ∈ pack.concepts` in `chat_turn`; reject/fallback rather than
  trusting client input
- Inject `content.explanation` + `content.worked_example` + `content.verification_question`
  into the system prompt — ground the model in authored material instead of its own recall
- Add one explicit line: *"You are only tutoring {subject} — {pack.title}. If asked about a
  different subject or a concept outside this pack, say so and suggest switching packs rather
  than answering."*
- Gate on `pack.source == "PLACEHOLDER"` (or content starting with `TODO`) — refuse to open a
  live session, return "this course isn't ready yet" instead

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
1. Gate placeholder packs (`source: PLACEHOLDER`) out of live chat/session entirely
2. Fix `ChatStartRequest`/`chat_start` to honour the student's selected concept, not
   `pack.concepts[0]`
3. Validate `concept_id` against `pack.concepts` in `chat_turn`
4. Ground the tutor system prompt in `content.explanation` / `worked_example` /
   `verification_question`; add the explicit subject-scope refusal line
5. Author real content (questions, hint ladders, worked examples) for the 3–5 packs the
   actual pilot households need; run the real NZQA marking-schedule verification gate on at
   least one pack (`services/marking_eval.py` — target exact≥85%, κ≥0.80 on real data, not
   the current `rewritten-from-rubric` placeholder gold set)

**P1 — usability**
6. Wire SMTP so the Saturday digest actually sends (renderer already exists in
   `services/digest.py`)
7. Add per-attempt model/provider field to `AttemptEvent` for future reliability comparison

**P2 — efficiency (do after P0/P1, not before)**
8. Add prompt caching to the tutor system prompt structure

**Explicitly not now:** billing/credits/Stripe, credential-schema engine, Next.js rewrite,
more curriculum packs. These are real Phase-B/roadmap items but are not what a friends-and-
family round needs, and adding them now repeats the breadth-over-depth mistake in §2.
