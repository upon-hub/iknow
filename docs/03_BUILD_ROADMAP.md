# EduTutor AI — Build Roadmap

> **This is the original aspirational plan, not current status.** The actual build
> took a leaner, demo-first path (zero-infra MVP) rather than this week-by-week
> sequence. For *what is actually built*, see **`docs/07_PROGRESS.md`**. Treat the
> phases below as intent and exit-criteria reference, not a checklist of done work.

**Horizon:** 16 weeks from kickoff to Phase A complete (personal use, validated on own kids).
**Operating mode:** Solo build, evenings/weekends, with Claude Code as primary execution multiplier.
**Validation gate:** Term 4 2026 NCEA L1 results for Student A. M5 → E7 movement is the true success metric.

---

## Phasing Rationale

The build is sequenced to put the **smallest useful slice** in front of the pilot students as fast as possible, then layer strategic capability above it. Tutoring engine first (daily product), parent visibility second (trust signal), pathway layer third (strategic differentiator). NCEA schema versioning runs as a parallel track because it has its own research timeline.

Anti-patterns this avoids:
- Building the full pathway dashboard before any student has used the tutoring loop.
- Building all subjects before validating the loop works for one.
- Treating Y9 and Y11 as the same product surface — they are not.

---

## Phase 0 — Foundations (Week 0, ~5 days)

**Goal:** Eliminate pre-build blockers. Nothing here is product code.

### Deliverables
- Decision: monorepo vs polyrepo. *Default: monorepo, pnpm workspace + uv workspace.*
- Repo bootstrapped with directory structure (see `04_DEV_ENVIRONMENT_SETUP.md`).
- Local dev stack running: Postgres 16 + pgvector, Redis 7, NATS, Langfuse self-hosted.
- Claude Code installed and configured. `CLAUDE.md` written for project context.
- Anthropic API key + budget alerts configured.
- Azure subscription + AU-East resource group provisioned (deployment infra later).
- `.env.example` and secret management pattern locked.
- Local quality gate documented: lint, typecheck, test before handoff.

### Exit criteria
- `docker compose up` brings full local stack online.
- Smoke test: FastAPI hello-world deployed locally, calls Claude API, returns response, traces in Langfuse.
- Claude Code can read project context and produce a working PR against a trivial issue.

### Risks
- Langfuse self-hosted setup time underestimated. *Mitigation:* fall back to Langfuse Cloud free tier for Phase A; self-host before Phase B.

---

## Phase 1 — Tutoring Engine MVP (Weeks 1–4)

**Goal:** Student A can run a Y11 Physics session end-to-end, with mastery tracked, against one concept cluster (Wave Behaviour).

### Why Wave Behaviour first
- Sits cleanly across NCEA L1 Physics (Wave standard) and CIE 9702 (AS Waves chapter).
- Pure conceptual content — no apparatus dependency.
- Has clear M-vs-E reasoning patterns in NZQA exemplars.
- Small enough to fully model in 4 weeks.

### Week 1 — Data foundations
- Curriculum ingestion: NCEA L1 Physics standards (3 standards in Wave domain), parsed and stored as structured concept graph.
- CIE 9702 syllabus ingestion: Waves chapter, mapped to NCEA equivalents.
- NZQA past papers for Wave Behaviour (3 years), exemplars for each grade band, marking schedules.
- Concept graph schema in Postgres. Concepts, prerequisites, surfaces, evidence rules.

### Week 2 — Mastery model + storage
- Implement three-hurdle scorer (Solve, Explain, Transfer).
- Implement mastery decay engine (exponential, half-life 14d, tunable per concept).
- Implement "Owned" gate (≥0.85 AND 5+ attempts AND 2+ surfaces AND 7+ days AND retest passed).
- Event sourcing for all attempts. Append-only ledger.
- Mastery state cache in Redis with rebuild from event store.

### Week 3 — Session loop (text only)
- Session orchestrator service. State machine: open → anchor → standard practice → transfer challenge → close.
- LLM prompt templates per session phase. Claude Sonnet routing for pedagogical turns; Haiku for classification/light tasks.
- Marking pipeline: student response → rubric extractor → grade band assignment → feedback generator.
- Frontend: minimal Next.js chat surface. Session start, message exchange, session close.
- Langfuse tracing on every LLM call.

### Week 4 — Calibration + first real sessions
- Student A runs first 5 sessions on Wave Behaviour. All instrumented.
- Manual review of every LLM turn for pedagogical quality. Adjust prompts.
- Mastery readings spot-checked against parent (you) qualitative read.
- Edge cases logged: frustration signals, off-topic drift, refusal patterns.

### Exit criteria
- Student A completes ≥5 sessions on Wave Behaviour.
- At least 2 sub-concepts reach "Owned" state.
- Marking output aligns with NZQA exemplars on ≥80% of sample answers (manual eval).
- Cost per session under $0.40 (Sonnet-heavy budget).

### Risks
- LLM marking inconsistency on E-level reasoning. *Mitigation:* exemplar-anchored prompting + rubric extraction as separate LLM call.
- Student A disengages because the chat feels generic. *Mitigation:* personality calibration in Week 4 — terse, direct, not cheerleader.
- Concept graph too coarse to drive useful mastery deltas. *Mitigation:* increase granularity if a single "concept" is taking >3 sessions to own.

---

## Phase 2 — Parent Visibility (Weeks 5–6)

**Goal:** Parent (you) sees weekly rollup that surfaces real signal, not vanity metrics.

### Week 5 — Rollup engine
- Concept-level state aggregator. Pulls from event store.
- Trajectory delta computation: current vs 4 weeks ago at concept-cluster level.
- Status mapper: raw mastery score → display state ("Owned", "Consolidating", "At Risk", "Untouched").
- "Grade 7 readiness %" calculator: concepts owned vs total required for E-level.

### Week 6 — Parent dashboard surface
- Next.js parent view. Read-only for Phase A.
- Weekly rollup card: concepts owned this week, concepts at risk, session completion rate.
- Concept-cluster heatmap (no per-question detail, no per-session drill-in).
- Saturday 06:00 NZT cron triggers email digest.

### Exit criteria
- You can answer "is this working?" in under 30 seconds from the dashboard.
- You receive Saturday morning digest reliably for 2 consecutive weeks.
- Student A is unaware of dashboard contents (autonomy preserved).

### Risks
- Parent dashboard becomes a distraction (you check it daily). *Mitigation:* deliberately rate-limit cache invalidation on parent-facing reads to weekly. Real-time is not a parent feature.
- Surfacing "At Risk" creates confrontational dynamic with student. *Mitigation:* dashboard frames negative states as "intervention windows", not "failures".

---

## Phase 3 — Pathway Layer (Weeks 7–9)

**Goal:** Doors-open dashboard live, with all reasonable endpoints modelled and trajectory tracked.

### Week 7 — Endpoint definitions
- Schema for `Endpoint`, `EntryRule`, `RequiredCapability`.
- All 12+ endpoints modelled: NZ general, NZ competitive, AU Go8 general/engineering/med, NZ Med via HSFY, UCAT-gated, Oxbridge.
- Each endpoint binds to one or more credential schemas (NCEA, NZCE/NZACE, IB, CIE A-Level).
- Backward-path generator: from endpoint requirements → required mastery state at each year level.

### Week 8 — ATAR conversion + credential schema engine
- Ingestion pipeline for ATAR conversion tables. 8 separate tables (Melbourne, UNSW, Sydney, Monash, ANU, UQ, UWA, Adelaide).
- Versioned, immutable storage. Annual refresh ritual documented.
- Credential schema engine: `ncea_v2024`, `ncea_v2028` (transition), `nzce_v2029`, `nzace_v2030`, `ib_v2024`, `cie_alevel_v2024`.
- Per-student cohort binding logic. Y11 student bound to current NCEA path; Y9 student flagged with schema uncertainty.

### Week 9 — Doors-open UX + state machine
- Three-state door model: `watching`, `deprioritised`, `ruled_out`.
- Transition logging with timestamp, trigger, reason.
- Parent-facing door card grid: status (open/narrowing/closing/closed), trajectory, requirements gap.
- "Confidence" indicator on Y9 student endpoints reflecting credential uncertainty.

### Exit criteria
- All 12 doors render with current status for Student A and Student B.
- One ATAR conversion table fully verified against published university source.
- Schema uncertainty visible on Student B's view ("Y12-Y13 credential model: 70% confidence").
- Door state transition tested end-to-end (you can deprioritise Oxbridge with one click).

### Risks
- ATAR ingestion is more manual than expected. *Mitigation:* accept it. Annual ritual, not automated.
- Modelling Health Sciences First Year correctly (it's pre-Med, not Med entry). *Mitigation:* model as separate endpoint with explicit "leads to" link.
- Y9 credential uncertainty surfacing creates parent anxiety. *Mitigation:* uncertainty display defaults to muted; you can opt into detail.

---

## Phase 4 — Scale to Subjects + Y9 (Weeks 10–13)

**Goal:** Extend tutoring engine to cover Math (both students), expand Physics to all major concept clusters, onboard Y9 with foundation-mode loop.

### Week 10 — Math L1 ingestion + integration
- NCEA L1 Math standards ingested. CIE 9709 mapped.
- Math-specific marking pipeline (handles step-by-step working, not just final answer).
- LaTeX rendering in chat surface.
- Re-use mastery + session orchestrator services as-is. Math becomes a subject pack, not a fork.

### Week 11 — Physics expansion
- Remaining NCEA L1 Physics clusters: Mechanics, Energy, Electricity, Atomic.
- CIE 9702 depth layer for each.
- Per-cluster transfer challenge libraries.

### Week 12 — Y9 foundation loop
- Y9 session loop: shorter (15–20 min), no credit pressure, no E-level transfer hurdle.
- Concept coverage tracking instead of mastery scores at output level.
- Streak mechanics with 1 free skip/week (auto-applied).
- Identity-first onboarding ("you're someone who shows up").
- Concept graph for Y9: Math (fractions → ratios → algebra → geometry), Science (forces → energy → particles → basic chem).

### Week 13 — Planning engine
- Year Plan generator: target endpoint(s) + school calendar → concept sequence.
- Weekly Agenda generator: pulls from Year Plan, adapts to mastery deltas.
- Daily Session selector: picks next concept based on mastery state, decay, and student-chosen rhythm.
- Feasibility check: refuses over-optimistic Year Plans at onboarding. Default pessimistic, alongside-school mode.
- Re-plan trigger: student can flag "this isn't working", system regenerates.

### Exit criteria
- Both subjects (Physics, Math) running for Student A.
- Student B onboarded with Y9 foundation loop, completing ≥3 sessions/week.
- Year Plan generated for Student A with concept-level coverage to NCEA L1 finals.
- Planning engine respects feasibility check (test: try to set unrealistic target, system pushes back).

### Risks
- Math marking is harder than Physics (step-by-step, multiple valid paths). *Mitigation:* allow LLM to evaluate working chain-of-thought, not just final answer. Higher token cost accepted.
- Y9 student bores out of habit loop. *Mitigation:* shorter sessions, variable rewards, identity framing rather than achievement framing.
- Planning engine's feasibility check rejects parent's preferred target. *Mitigation:* surface the rejection reason transparently (concepts behind, time available, decay rate).

---

## Phase 5 — Hardening (Weeks 14–16)

**Goal:** Production-grade reliability for two-student daily use. No fragility on the daily critical path.

### Week 14 — Observability + cost control
- OpenTelemetry instrumentation across all services.
- Grafana dashboards: session latency, LLM cost per session per subject, mastery progression rates.
- Cost alerts: per-day, per-student budget thresholds.
- Langfuse production traces with PII scrubbing.

### Week 15 — Reliability + recovery
- Event store backup strategy. Postgres point-in-time recovery configured.
- Redis cache rebuild from event store tested end-to-end.
- LLM fallback chain: Sonnet primary → Opus on hard cases → GPT-5 / Gemini-3 if Anthropic unavailable.
- Retry logic with exponential backoff on all external calls.
- Session resume: student can drop and resume mid-session within 24h.

### Week 16 — Phase A acceptance + Phase B gate prep
- Full retrospective on 12 weeks of use data.
- Mastery progression analysis: did Student A move toward E-level?
- Honest assessment: which parts of the system added value, which didn't.
- Decision document: proceed to Phase B (productisation) or not.
- If proceeding: capture remaining items as Phase B backlog.

### Exit criteria
- 30-day uptime ≥ 99% on local stack.
- Cost per student per month under $35 (well within $15–50 COGS target).
- Student A demonstrably ahead on Wave Behaviour and at least one Math cluster vs baseline.
- You have written confidence statement on whether the system is replacing the tutor.

### Risks
- Phase A "proves nothing" because Student A would have improved anyway. *Mitigation:* concept-level granularity in mastery tracking gives causal evidence on specific clusters. Tutor was never tracking at this granularity.
- Burnout on solo build. *Mitigation:* this 16-week plan assumes 10–15 hours/week, not 40. Stretch is permitted; collapse is not.

---

## Phase 6 — Phase B Pre-Productisation Gate (Conditional, Post-Week 16)

Only triggers if Phase A proves the engine works.

- Legal review: NZ Privacy Act 2020, school internal-assessment status, COPPA equivalents for AU.
- Cohort expansion: 5–10 NZ Y11/Y12 Scholarship students at $249/month.
- Outcome measurement design: control group methodology, baseline comparison.
- Productisation backlog from Phase A retro.
- Pricing model A/B tests.
- B2B2C school pilot conversation framework.

---

## Phase 7 — NCEA Schema Versioning (Parallel Track, Weeks 1–16)

Runs alongside main build. ~2–3 hours/week.

### Tasks
- Track NCEA reform consultation outcomes monthly.
- Document each credential schema as it locks: NCEA L1 (current), NCEA L1 (2027 transition), NZCE (Y12 from 2029), NZACE (Y13 from 2030).
- Map equivalences and breakpoints between schemas.
- Maintain schema metadata in `CLAUDE.md` (the planned `02_TECHNICAL_ARCHITECTURE.md` was never written).

### Decision points
- 2026 mid-year: NZQA publishes consultation outcome — does NCEA replacement go ahead?
- 2027 start: First L2 transition cohort — does Y10 student need schema update?
- 2028 start: First NZCE cohort confirmed — Y11 student schema locks.

### Why parallel track
This is policy-driven, not engineering-driven. It moves on its own timeline. Treating it as a feature in any phase risks blocking that phase on external decisions.

---

## Critical Path Dependencies

```
Phase 0 ──> Phase 1 ──> Phase 2 ──> Phase 3 ──> Phase 4 ──> Phase 5 ──> Phase 6 (gated)
              │                                     │
              └─ Curriculum ingestion is bottleneck
                                                    │
                                                    └─ Subject expansion can parallelise

Phase 7 (parallel, runs throughout) ────────────────────────────────────────────────────>
```

**The single biggest risk to the schedule is Phase 1 Week 1 (curriculum ingestion).** If concept graph modelling takes longer than a week, every subsequent phase slips. Recommendation: timebox to 5 working days. If incomplete, ship rough version and refine inline. Do not wait for "perfect" graph before shipping the session loop.

---

## What Is Deliberately Excluded From Phase A

- Voice surface (Node 22 voice edge) — defer to Phase B.
- Vision surface (image input for handwritten work) — defer to Phase B.
- Whiteboard surface — defer to Phase B.
- Mobile app — Phase A is web only.
- Multi-tenant isolation — Phase A is single-household.
- Stripe / billing integration — irrelevant for personal use.
- Authentication beyond simple passwordless — single-household.
- Internationalisation — English-only Phase A.
- Gamification beyond streak + skip — explicitly avoided to prevent dopamine loops.
- AB testing infrastructure — sample size of 2.
- Marketing site, landing pages, public surfaces — irrelevant for Phase A.

Each of these is real work. None of it produces evidence the engine works. All are deferred until Phase B gate passes.
