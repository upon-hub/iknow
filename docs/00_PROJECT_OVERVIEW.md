# EduTutor AI — Project Overview

**Status:** Pre-build. Architecture locked, build sequence locked, pilot cohort defined.
**Owner:** Lawrence (ThinkIT, Auckland).
**Last updated:** 2026-04-29.

---

## What This Is

A curriculum-aware learning operating system for secondary students. Daily AI tutoring engine sits underneath a multi-year pathway-readiness layer. Designed to:

1. Replace external tutoring with on-demand, mastery-tracked AI sessions.
2. Give parents visibility into concept-level progress without exposing per-session data.
3. Track which university/credential doors remain open across NZ + AU Go8 over a 2–4 year horizon.

The product is **not** an AI chatbot for homework. It is an accountability and progression system that uses AI as the execution layer.

---

## Origin

Built first to solve a personal problem: two kids (Y11 NCEA L1, Y9 foundation), $500–1,000/month external tutor spend, no visibility between term reports, no way to know what they don't know. Scope is now:

- **Phase A (current):** Personal use system for two pilot students. Validate engine and pathway layer against real NCEA L1 outcomes by Term 4 2026.
- **Phase B (2027+):** Productise if engine demonstrably moves M5 → E7 in pilot cohort. NZ Scholarship wedge first.

This dual framing is intentional. Architecture is built for productisation; current operational rigour is sized for two students.

---

## Pilot Cohort

| Student | Year | Curriculum | Subjects (in scope) | Current state | Target |
|---|---|---|---|---|---|
| Student A | Y11 (2026) | NCEA L1 + CIE depth (9702/9709) | Physics, Math | M5 average | E7 average by Y11 finals |
| Student B | Y9 (2026) | NCEA L1 prep, IB optionality | Math, Science (foundational) | Unknown — gap detection mode | Concept coverage + habit formation |

Y11 finishes under existing NCEA framework. Y9 will likely sit NZCE (2029) and NZACE (2030) — **different qualification entirely**. System must handle both credential schemas in parallel. See `02_TECHNICAL_ARCHITECTURE.md` § Credential Schema Engine.

---

## Architecture Pillars (Locked)

### 1. Three decoupled layers
- **Token/Credit Economy:** billing substrate, modality-metered (text 1×, voice 10×, vision 5×, essay 15×, scholarship-mode 3×).
- **Interaction Surfaces:** chat, voice, vision, whiteboard. Each surface emits structured events.
- **Curriculum Packs:** swappable. NCEA L1 + CIE 9702/9709 first; IB, Cambridge IGCSE, Scholarship later.

### 2. Three nested loops
- **Year Plan:** target endpoint(s) + NZ school calendar.
- **Weekly Agenda:** concept sequence chosen by system; rhythm chosen by student.
- **Daily Session:** 10–45 min, habit-optimised, calibrated to mastery state.

### 3. Mastery model
- **Three-hurdle verification:** Solve (0.3) + Explain (0.4) + Transfer (0.3).
- **Owned threshold:** mastery ≥ 0.85 AND 5+ attempts AND 2+ surfaces AND 7+ days since first seen AND passed spaced retest.
- **Decay:** exponential, half-life 14 days (tunable per concept).
- **Invisibility rule:** mastery score never shown to students. Parent dashboard shows directional state only ("Owned", "Consolidating", "At Risk").

### 4. Endpoint architecture (doors-open dashboard)
Multi-endpoint readiness tracker. Tracks all reasonable doors in parallel, surfaces narrowing/closing trajectories, lets parent and student manage door state explicitly.

Endpoints currently modelled:
- NZ general (UoA, Otago, VUW, Canterbury)
- NZ competitive (Engineering, Architecture, Health Sciences First Year)
- AU Go8 general (Arts, Science, Commerce, Design, IT)
- AU Go8 engineering (Melbourne, UNSW, Sydney, Monash)
- AU Med direct entry (Monash, UNSW, Adelaide, UQ, UWA)
- NZ Med via HSFY (Auckland, Otago)
- UCAT-gated pathways (separate Y12 H2 prep track)
- Oxbridge / UK top tier (effectively closed without A-Level switch — flagged but deprioritised)

---

## Decisions Locked (Decision Log)

| # | Date | Decision | Rationale |
|---|---|---|---|
| 1 | Earlier | Accountability-first, not AI-first positioning | Market is filling with generic AI tutors; differentiator is progression + parent proof |
| 2 | Earlier | Mastery score invisible to students | Prevents metric-gaming over genuine understanding |
| 3 | Earlier | Parent sees weekly rollups only, never per-session | Preserves student autonomy (SDT lever) |
| 4 | Earlier | Planning engine built early (Weeks 6–8), not deferred | Spine of the product |
| 5 | Earlier | Feasibility check refuses over-optimistic plans at onboarding | Default pessimistic; trust through honesty |
| 6 | Earlier | Fork C GTM (Scholarship wedge first if productising) | Narrowest, most measurable, highest ACV |
| 7 | This session | Personal-use Phase A precedes productisation | Pilot on own kids before market validation |
| 8 | This session | Tutoring engine is the daily product; pathway layer sits above | Resolves "tutor replacement vs pathway finder" tension |
| 9 | This session | Three-state door UX (watching / deprioritised / ruled_out) | Avoids both silent filtering and binary rule-out |
| 10 | This session | Maintain 8 separate ATAR conversion tables, never average | Asymmetry across Go8 universities is the actual signal |
| 11 | This session | Dual cadence recompute — on-event + Saturday 06:00 NZT cron | Immediacy + trajectory both matter |
| 12 | This session | Credential schema versioning is a first-class module | NCEA reform 2027–2030 means Y9 and Y11 kids sit different qualifications |
| 13 | 2026-04-30 | Two-path cloud deployment (Path A: Fly.io+Supabase+Ollama for Phase A; Path B: Azure Container Apps for Phase B) | Phase A cost ~NZD $45/mo (down from $80 budget); preserves Phase B enterprise compliance path |
| 14 | 2026-04-30 | Ollama Cloud Pro replaces Anthropic as primary LLM | Flat USD $20/mo, multi-agent routing (gpt-oss/llama3.3 tutor, qwen3 classifier, deepseek-r1 hard cases). 3 concurrent sessions = Phase A capacity. Anthropic retained as resilience fallback only |
| 15 | 2026-04-30 | Supabase Free tier for Phase A database | Sydney region (ap-southeast-2) confirmed. pgvector built-in. $0 at 2-student scale. Pause-after-7-days inactivity not a concern with daily use |
| 16 | 2026-05-11 | Adopt four Bloom (`upon-hub/bloom`) patterns into Phase A; reject three | Adopted: (a) `???` inline confusion markers as a `ConfusionMarked` event feeding three-hurdle scoring; (b) behavioural-outcome lint on mastery item statements (`packages/curriculum-packs/_lint/`); (c) Daily Session "anchor must review prior questions + unresolved confusion" rule; (d) hard cap of 2 Socratic rounds per stage in `llm/client.py`. Rejected: showing mastery checkmarks to students (violates Decision #2), filesystem-as-truth (we are event-sourced), and skipping the spaced-retest gate. Quarterly OSS audit ritual via `docs/10_INSPIRATION_WATCHLIST.md` + `.claude/agents/inspiration-scout.md` |

---

## Open Questions (Will Block Build If Not Resolved)

| # | Question | Resolution path |
|---|---|---|
| 1 | Classifier 95% accuracy: fast-path only or LLM fallback in hot path? | Decide after Week 4 ingestion benchmarks |
| 2 | Bilingual Mandarin pack approach | Out of scope for Phase A. Revisit Phase B. |
| 3 | DKT vs BKT-alone complexity ROI | Default BKT for Phase A. DKT only if BKT fails to discriminate at E-level. |
| 4 | Plan-negotiation UI design | Wireframe required before Week 6 |
| 5 | School internal-assessment legal status (productised version) | Out of scope for Phase A |
| 6 | Elite human coach: contractors vs employees | Out of scope for Phase A |
| 7 | Y9 credential model uncertainty (NZCE vs NCEA transition) | System must surface uncertainty, not pretend to resolve |
| 8 | Parent dashboard config granularity | Test in Stage B with own kids before locking |

---

## Living Documents (Project Reference Set)

| File | Purpose | Update cadence |
|---|---|---|
| `00_PROJECT_OVERVIEW.md` | This file. Master status. | After every major decision |
| `01_PRODUCT_STRATEGY.md` | Market, GTM, pricing, risks, metrics | Weekly during active strategy work |
| `02_TECHNICAL_ARCHITECTURE.md` | Stack, data model, services, AI policy, pack format, credit ledger, privacy | After every architecture decision |
| `03_BUILD_ROADMAP.md` | 16-week build plan, phase exit criteria, risks | Weekly during build |
| `04_DEV_ENVIRONMENT_SETUP.md` | Local + cloud setup, repo structure, run commands | When stack changes |
| `05_CLAUDE_CODE_GUIDE.md` | How to use Claude Code on this codebase | When workflows change |
| `06_CLOUD_DEPLOYMENT_GUIDE.md` | Path A (Fly.io+Supabase+Ollama) and Path B (Azure) deployment, executed Week 14 | When deployment target changes |
| `07_PLATFORM_SAAS_REFERENCE.md` | 2026 SaaS landscape — project-agnostic vendor reference for future builds | Quarterly pricing re-verification |
| `10_INSPIRATION_WATCHLIST.md` | OSS projects + research worth tracking for ideas (bloom, dspy, mirascope, langroid, …) | Quarterly inspiration audit via `inspiration-scout` subagent |

---

## Single-Sentence Pitch (Internal Use)

A tutor that never gets tired, calibrates to the exact gap every session, marks against the actual exam rubric, and reports weekly to the parent against the universities the kid hasn't ruled out yet.
