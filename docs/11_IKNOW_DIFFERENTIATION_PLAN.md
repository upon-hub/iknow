# iKnow differentiation gap analysis and Phase 1 build plan

## Executive summary

The 7 differentiators in the user's memo are already partially present in the
iknow Phase A codebase, but the wiring between them was broken or missing. The
backend has a sound mastery engine, event store, curriculum packs, marking
pipeline, and parent rollup. The frontend (`static/index.html`) has been
re-skinned to a three-pane chat workspace and references richer endpoints
(`/api/subjects`, `/api/chat/*`, `/api/parent/children/*`) that **did not exist
in `main.py` until Phase A3–A5 was implemented**. The old `static/demo.html`
artifact has been removed and the canonical live surface is now `index.html`.

This document maps each differentiator to the current code, identifies the gap,
and proposes a minimum viable implementation sequence that keeps Phase A
zero-infrastructure.

---

## 1. Current architecture snapshot

### What is already built (backend)

| Component | Status | Key files |
|---|---|---|
| Event-sourced mastery engine | ✅ | `services/mastery_engine.py`, `models/domain/mastery.py` |
| Append-only JSONL event store | ✅ | `storage/event_store.py` |
| Curriculum pack loader | ✅ | `curriculum/pack.py` |
| Marking pipeline (extract → grade) | ✅ | `services/marking.py`, `llm/client.py` |
| Session state machine (3 phases) | ✅ | `services/session_orchestrator.py` |
| Parent rollup + digest | ✅ | `services/rollup_engine.py`, `services/digest.py` |
| Auth (student/parent, child profiles) | ✅ | `auth/*` |
| Pack catalogue endpoint | ✅ | `GET /api/packs`, `GET /api/packs/{pack_id}` |
| Session endpoint | ✅ | `POST /api/session`, `POST /api/session/{id}/turn` |
| Parent endpoints | ✅ | `/api/parent/{student_id}` family |

### What the new frontend expects but the backend does not provide

All endpoints referenced by the new frontend are now implemented:

| Frontend call | Purpose | Backend status |
|---|---|---|
| `GET /api/subjects` | Hierarchical subject → system → pack tree | ✅ `GET /api/subjects` |
| `POST /api/chat/start` | Start a conversational tutoring session | ✅ `POST /api/chat/start` |
| `POST /api/chat/{id}` | Send a chat message and get a tutor reply | ✅ `POST /api/chat/{session_id}` |
| `GET /api/chat/memory/{pack_id}` | Pack-level learner memory for the right pane | ✅ `GET /api/chat/memory/{pack_id}` |
| `GET /api/chat/practice/{pack_id}/{concept}` | Fetch a practice question with hint ladder | ✅ `GET /api/chat/practice/{pack_id}/{concept_id}` |
| `GET /api/pack/{pack_id}/concept/{concept_id}` | Full micro-lesson for a concept | ✅ Added |
| `POST /api/parent/children/link` | Link an existing student to a parent | ✅ `POST /api/parent/children/link` |
| `GET /api/parent/children` | List linked children for parent view | ✅ `GET /api/parent/children` |
| `DELETE /api/parent/children/{id}` | Remove a linked child | ✅ `DELETE /api/parent/children/{child_user_id}` |

Auth child profiles exist (`/auth/children`), but they are parent-created child
profiles, not linking of existing student accounts. The frontend's parent view
now uses `/api/parent/children` linking.

### What the old test expects

`test_api_demo.py` has been removed. The canonical `index.html` surface is tested
by API contract tests in `tests/test_api_integration.py`, which assert the
student UI strings and the full chat/session/diagnostic/parent flow.

---

## 2. Mapping the 7 differentiators to gaps

### Differentiator 1 — Kill the black-box diagnostic

**Goal:** A structured concept inventory tied to the syllabus, not an LLM-generated
zero-shot quiz.

**Current state:** Each pack already has `criteria` (syllabus concepts) and
`questions.yaml` with phase-keyed questions. The session state machine is a
deterministic `open → anchor → standard_practice → transfer_challenge → close`
loop that uses those questions.

**Gap:** There is no explicit *diagnostic* phase before the teaching loop. The
student currently jumps straight into the first concept of a pack and the
first phase question. A diagnostic should sample every concept in the pack with
one quick check, then compute a gap map.

**Fix:** Add a `GET /api/diagnostic/{pack_id}` endpoint that returns one
anchor-style question per concept, and a `POST /api/diagnostic/{pack_id}/submit`
endpoint that grades the batch and returns `{concept_id: display_state}`.
Internally this just emits multiple `AttemptEvent`s with `surface=Surface.QUIZ`
and `hurdle=Hurdle.SOLVE`, then calls `project_concept` for each concept.

### Differentiator 2 — Make the gap map actionable

**Goal:** Every weak concept becomes micro-lesson → worked example → your-turn
→ review queue.

**Current state:** The frontend shows a concept list in the right pane with
`Owned / Consolidating / At Risk / Untouched` states. There is a "practice bar"
that suggests a next question.

**Gap:** There is no structured micro-lesson content per concept. `questions.yaml`
only carries one question per phase, not per concept. The review queue is
frontend-only and not persisted as a first-class learner model.

**Fix:** Extend pack YAML to include a `concepts:` section with per-concept
`explanation`, `worked_example`, `your_turn_question`, and `verification_question`.
Add `GET /api/pack/{pack_id}/concept/{concept_id}` to return this material.
Store a `LearnerState` projection (computed from events) that exposes
`weak_concepts`, `review_queue`, `next_focus`, and `suggested_next`.

### Differentiator 3 — Hint ladder instead of answer dumping

**Goal:** Enforce: simpler question → first step only → worked example → answer +
immediate follow-up.

**Current state:** The frontend references `hint_ladder`, `first_step`,
`strong_answer`, and `follow_up` from `activePracticeQuestion`, but the backend
endpoint `GET /api/chat/practice/{pack_id}/{concept}` does not exist.

**Gap:** No structured hint ladder data or enforcement. The chat endpoint would
be free-form LLM chat, which naturally answer-dumps.

**Fix:** The new `/api/chat/practice/{pack_id}/{concept}` returns a question
object with `hint_ladder` (array of 4 strings), `first_step`, `worked_example`,
`answer`, `follow_up`. The tutor system prompt for the chat endpoint must be
instructed to follow the ladder and to refuse giving the final answer until the
student has received at least hints 1–3.

### Differentiator 4 — Persistent memory per student

**Goal:** Open with "Last time you were working on X. Continue?" and never make
the student re-explain.

**Current state:** Frontend persists `activeCourse`, `chatSessionId`,
`chatMessages`, `activeConcept` in `localStorage` (CLAUDE.md allows non-sensitive
UI state). Backend events persist every graded attempt.

**Gap:** There is no server-side learner model that the tutor can query to open
a session. The chat/session start has no memory of recent mistakes, preferred
examples, or confidence.

**Fix:** Add a `LearnerState` model and `GET /api/student/state` endpoint. It is
a pure projection over events plus the pack concept list. Fields:
- `last_session_at`, `last_concept_id`, `last_pack_id`
- `concept_states: dict[concept_id, DisplayState]`
- `weak_concepts`, `review_queue`, `untouched_concepts`
- `recent_mistakes: list[concept_id]`
- `preferred_example_domain` (optional, derived from parent profile notes)

The tutor system prompt is then injected with this state before each chat turn.

### Differentiator 5 — Parent visibility

**Goal:** Parent dashboard showing covered topics, weak topics, time spent, next
focus.

**Current state:** Parent dashboard exists (`static/parent-dashboard.html`) and
backend already provides `/api/parent/{student_id}`, `/rollup`, `/digest`.

**Gap:** The dashboard front-end expects `/api/parent/children` linking, which
does not exist. Also "time spent" and "next focus" are not computed.

**Fix:**
- Add a lightweight linking table (SQLite in auth DB) mapping parent user_id →
  child user_id. Expose `POST /api/parent/children/link` and `GET/DELETE
  /api/parent/children`.
- Compute `time_spent_minutes` from session event timestamps (first → last event
  per session_id).
- Add `next_focus` to the rollup payload using the existing review-queue logic.

### Differentiator 6 — Source control done correctly

**Goal:** Tie uploaded sources to curriculum outcomes; cite "Year 11 algebra
notes, section 4".

**Current state:** No source upload feature exists in backend. The vision
endpoint accepts a single image.

**Gap:** This is the largest Phase B feature. For Phase A, the minimum is to
extend `questions.yaml` / pack metadata with `source_ref` fields that name the
student's notes/textbook chapter, so the tutor can cite them when explaining.
A real upload → concept-anchoring pipeline is out of Phase A scope per
CLAUDE.md.

### Differentiator 7 — Tone and scaffolding

**Goal:** Tutor tone rules; no AI speak; short core idea + worked example + your
turn; specific feedback.

**Current state:** The chat endpoint does not exist, so there is no tutor
system prompt enforcing tone. The existing marking pipeline only returns a band
and reasoning, not scaffolded responses.

**Fix:** Create a strict tutor system prompt for `/api/chat/{id}`. Prompt
rules:
- Never start with "As an AI", "That's a great question", or "Let me know…".
- One-line core idea first.
- Then a worked example (if relevant).
- Then a your-turn question.
- If stuck, escalate through the hint ladder.
- Feedback must be specific, not generic praise.

Inject learner state into the prompt so the tutor can say "Last time you were
working on X. Continue?"

---

## 3. Recommended build sequence (Phase A)

The user already proposed 5 phases. These map onto the current codebase as
follows, with the minimum changes needed to make each phase actually runnable.

### Phase A1 — Canonical surface and subjects

1. The canonical live student surface is `static/index.html`. The old
   `static/demo.html` artifact has been removed. `main.py` serves `index.html`
   at `/`.
2. Add `GET /api/subjects` that returns a tree from `_registry.all()` (done).
3. Add `GET /api/packs/{pack_id}/concepts` returning the concept list for the
   right pane (done).
4. Add `GET /api/packs/{pack_id}/ready` preflight so the UI can warn before a
   non-ready pack is opened (done).

**Stop condition:** `uv run pytest -q` passes; `/api/health` returns the subject
and pack tree; the student page renders without console errors.

### Phase 2a — Content Authoring QA (run before any pack is marked "ready")

This phase runs **before** Phase A2's diagnostic and gap-map logic is turned on
for a pack. A pack that is code-complete or question-complete is still not ready
until it passes this gate.

A programmatic gate runner is available:
```bash
cd apps/api && uv run python -m edututor_api.scripts.qc_gate
```
It checks source references, human verification, standard codes, concept
content completeness, hint-ladder length, and numeric answer visibility. It exits
non-zero until all packs pass, so it can be wired into CI once the content set
is mature. Manual gates (past-paper cross-check, second-opinion spot-check) still
require human sign-off and are reported as failures until populated.

#### Goal

Every question, worked example, and concept explanation in a content pack must
be traceable to an authoritative source and verified by a qualified human — not
just AI-generated and shipped. This phase produces the actual `pack.yaml` /
`questions.yaml` content, and defines the process that turns a "draft" pack
into a "ready" pack.

#### Source-of-truth requirements (per qualification)

- **Cambridge (IGCSE/AS/A-Level)**: official syllabus PDF for the relevant
  exam years (e.g. Cambridge IGCSE Physics 0625, 2023–2025 and 2026–2028
  versions differ — use the correct one), plus past papers, examiner reports,
  and specimen paper answers, all publicly available from Cambridge
  International's site.
- **NCEA**: the relevant Achievement Standard documentation and assessment
  schedules from NZQA, plus exemplar/exam papers where available.
- **IB (MYP/DP)**: the official subject guide for the relevant syllabus/
  first-assessment year, plus specimen papers.
- No content should be authored from memory or general AI knowledge alone — the
  specific document version must be identified and named before writing begins.

#### Content structure requirements

Each pack's `questions.yaml` entries must include:

```yaml
- id: elec-q1
  concept_id: current-and-charge        # maps to Phase 2's concepts table
  standard_code: "0625-4.2"             # syllabus section/objective reference
  source_ref: "Cambridge IGCSE Physics 0625, 2023-2025 syllabus, section 4.2"
  question: "..."
  worked_example: "..."
  sample_answer: "..."
  difficulty: anchor | practice | challenge
  verified_by: null                     # filled in at sign-off, see below
  verified_at: null
```

A pack cannot be marked `ready` while any entry has `source_ref: null` or
`verified_by: null`.

#### Tasks

1. **Draft generation**: author (or AI-assist draft) each question/example
   against the named source document, tagging `concept_id`, `standard_code`, and
   `source_ref` at creation time — not retrofitted later.
2. **Independent recomputation check (automated)**: for any question with a
   numeric answer, write a small script that evaluates the stated formula with
   the stated inputs and asserts it matches the stated answer/units. Run this
   over every pack before human review — catches arithmetic/unit errors cheaply
   and consistently.
3. **Cross-check against past papers**: for each pack, sample at least 2–3 real
   past-paper questions on the same topic and confirm the pack's difficulty
   pitch, command words (e.g. "state," "explain," "calculate"), and expected
   answer depth are consistent with the actual exam style for that
   qualification/level.
4. **Common-misconception pass**: where examiner reports are available, check
   whether the pack's explanations address the specific misconceptions examiners
   flag as common for that topic — this is what makes the tutoring genuinely
   useful versus generically correct.
5. **Subject-matter human sign-off**: a person who has taught or examined the
   specific syllabus reviews every question in the pack, fills in `verified_by`
   (their name/ID) and `verified_at`, and either approves or sends back with
   specific correction notes.
6. **Version control**: `pack.yaml`/`questions.yaml` live in source control; a
   pack only moves from `draft` to `ready` via a reviewed pull request, never a
   direct edit. Maintain a changelog per pack so any later-discovered error can
   be traced to when it was introduced and by whom.
7. **Re-verification trigger**: if the syllabus is updated for a new exam year
   (e.g. Cambridge's 2026–2028 update), flag all packs referencing the old
   syllabus version for re-review rather than assuming they still apply
   unchanged.

#### QC Gate — must all pass before a pack can be marked "ready" / before Phase A2's tracking logic is turned on for that pack

- [ ] Every question/example in the pack has a non-null `source_ref` pointing to
      a specific, correctly-versioned syllabus document, past paper, or
      examiner report.
- [ ] The automated recomputation check passes for 100% of numeric questions in
      the pack — zero arithmetic/unit mismatches.
- [ ] At least 2–3 questions per pack have been manually cross-checked against a
      real past paper for difficulty/style consistency, with notes on what was
      compared.
- [ ] A qualified subject-matter reviewer (not the original author) has signed
      off on every question in the pack, with `verified_by`/`verified_at`
      populated for all entries.
- [ ] The pack exists in version control with a merged, reviewed PR — no direct
      unreviewed edits.
- [ ] `concept_id` and `standard_code` values in the pack match real, existing
      rows in the `concepts` table (no orphaned or placeholder concept
      references).
- [ ] A second person (not the reviewer or author) spot-checks 10% of the pack's
      questions independently and confirms agreement with the sign-off — a
      lightweight second-opinion check to catch reviewer error, not just author
      error.

**Only once all seven boxes are checked does a pack flip from `draft` to
`ready`, and only then should Phase A2's tracking logic
(`student_concept_status`) start operating against it.** A pack that is
"code-complete" but hasn't passed this gate is not ready, regardless of how
confident the draft looks.

### Phase A2 — Diagnostic + gap map

1. Add `Surface.QUIZ` and a diagnostic attempt type (re-use `AttemptEvent` with
   `surface=QUIZ`, `hurdle=SOLVE`).
2. Add `GET /api/diagnostic/{pack_id}` and `POST
   /api/diagnostic/{pack_id}/submit`.
3. Add a diagnostic UI in the student surface: on first pack entry, ask the
   student to do one quick check per concept, then show the gap map.

**Stop condition:** A new student can take a diagnostic and see every concept
labelled `Owned / Consolidating / At Risk / Untouched`.

### Phase A3 — Micro-lessons + hint ladder

1. Extend `questions.yaml` schema with a `concepts:` map per concept (done).
2. Add `GET /api/pack/{pack_id}/concept/{concept_id}` (done).
3. Implement the chat system prompt and `POST /api/chat/start`, `POST
   /api/chat/{id}`, `GET /api/chat/practice/{pack_id}/{concept}` (done).
4. Wire the hint-ladder chips in the UI to actually call a backend that returns
   the next hint, not dump the full answer.

**Stop condition:** A student can ask the tutor for help, receive a short
explanation + worked example + your-turn, then use hint chips that escalate
without ever showing the final answer first.

### Phase A4 — Learner state + parent link + dashboards

1. Add `LearnerState` model and `GET /api/student/state` (implemented as
   `GET /api/chat/memory/{pack_id}` which returns the per-pack learner state
   projection).
2. Inject learner state into the tutor system prompt so the chat opens with
   continuation context (done).
3. Add parent-child linking endpoints (done).
4. Add `time_spent_minutes` and `next_focus` to parent payloads (done).

**Stop condition:** The student chat opens with a continuation prompt; the
parent dashboard shows linked children, weekly rollup, time spent, and next
focus.

### Phase A5 — Source anchoring (minimum)

1. Add optional `source_ref` fields to concept content and rubric criteria (done).
2. In the tutor prompt, instruct the model to cite the source_ref when
   explaining a concept (done).
3. Add `/api/packs/{pack_id}/qc` returning Phase 2a QC gate status (done).
4. Add a CI-ready gate runner at `apps/api/src/edututor_api/scripts/qc_gate.py`.

**Stop condition:** Tutor replies can include a citation like "This is covered
in your Year 11 physics notes, section 4." and the QC gate can be run from
`uv run python -m edututor_api.scripts.qc_gate`.

---

## 4. Data model additions

### `models/domain/learner_state.py`

```python
class LearnerState(BaseModel):
    student_id: str
    pack_id: str
    concept_states: dict[str, DisplayState]
    weak_concepts: list[str]           # At Risk
    consolidating_concepts: list[str]  # Consolidating
    review_queue: list[str]            # weak + due-for-retest
    untouched_concepts: list[str]
    last_session_at: datetime | None
    last_concept_id: str | None
    next_focus: str | None
    total_attempts: int
    total_sessions: int
    time_spent_minutes: int
```

Computed purely from events + pack concept list; no extra storage needed.

### `models/domain/concept_content.py`

```python
class ConceptContent(BaseModel):
    concept_id: str
    explanation: str            # one-line core idea
    worked_example: str
    your_turn_question: str
    verification_question: str
    hint_ladder: list[str]      # 4 rungs
    source_ref: str | None      # e.g. "Year 11 algebra notes, section 4"
```

Loaded from pack YAML.

### `curriculum/pack.py` extension

- `CurriculumPack.concepts: list[str]` already derivable from criteria.
- Add `CurriculumPack.content_for(concept_id) -> ConceptContent | None`.
- Extend `_load_questions` to also parse the new `concepts` section.

---

## 5. API surface additions

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/subjects` | Hierarchical catalogue |
| GET | `/api/packs/{pack_id}/concepts` | Concept list for a pack |
| GET | `/api/diagnostic/{pack_id}` | Diagnostic question batch |
| POST | `/api/diagnostic/{pack_id}/submit` | Submit diagnostic answers |
| POST | `/api/chat/start` | Start conversational session |
|| POST | `/api/chat/{session_id}` | Chat turn |
|| GET | `/api/chat/practice/{pack_id}/{concept_id}` | Practice question + hint ladder |
|| GET | `/api/student/state?pack_id=` | Learner state projection |
|| GET | `/api/packs/{pack_id}/qc` | Phase 2a content QA gate status |
|| POST | `/api/parent/children/link` | Link existing student |
|| GET | `/api/parent/children` | Linked children |
|| DELETE | `/api/parent/children/{child_user_id}` | Unlink child |

---

## 6. Frontend changes required

1. **Canonical surface:** The old `demo.html` artifact has been removed and
   `main.py` now serves `static/index.html` at `/`.
2. **Right pane:** currently renders `activeCourse.concepts` as a list. Extend it
   to show the diagnostic entry point, review queue, and a "continue last topic"
   card when learner state returns a `last_concept_id`.
3. **Chat prompt enforcement:** the chat composer chips (`Explain simply`,
   `Practice me`, `Check my working`) should send explicit intent markers so the
   backend can apply the right scaffolding mode.
4. **Parent view:** replace the conflated `/auth/children` logic with
   `/api/parent/children` linking. Add display of `time_spent_minutes` and
   `next_focus` (backend done; UI wiring remains).

## 7. Quality gates

The project now runs three automated gates and one content gate:

- `uv run pytest -q`
- `uv run ruff check .`
- `uv run mypy .`
- `uv run python -m edututor_api.scripts.qc_gate`

All must be green before a phase is considered complete. The QC gate currently
fails all packs because manual sign-off fields are not populated; this is
expected until content review is scheduled.

## 8. Stop conditions and verification

For each phase:

- `uv run pytest -q` passes.
- `uv run ruff check .` is clean.
- `uv run mypy .` is clean.
- `uv run python -m edututor_api.scripts.qc_gate` reports the expected
  readiness state for the pack being promoted.
- Browser smoke test: student can log in, see subjects/courses, run a diagnostic
  or chat, and see the gap map update.
- Parent smoke test: parent can link child, see rollup, digest, and next focus.

---

## 9. What not to build now

Per CLAUDE.md Phase A scope, do **not** add:
- Real source upload/PDF parsing pipeline.
- Multi-tenancy, Stripe, mobile app.
- Next.js rewrite.
- Redis/Postgres migrations (the event-store interface stays async-swappable).
- Voice/vision/whiteboard tutoring surfaces.

The user's memo Phase 5 "upload notes / PDFs" should be implemented as the
minimum `source_ref` citation feature described above, with a clear note that
full upload + vector anchoring is Phase B.

---

## 10. First concrete commit

The first PR should be **Phase A1 only**: canonical surface, fix the test, and
add `/api/subjects` + `/api/packs/{pack_id}/concepts`. This unblocks the
frontend-backend contract and makes the test suite green again. Subsequent
phases build on that base.
