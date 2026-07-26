# iKnow Subject-First Learning Flow Implementation Plan

> **For Hermes:** Use loop-engineering principles: make the smallest useful change, verify with real evidence, and convert repeat pain into durable product behavior.

**Goal:** Turn iknow.co.nz into a simple subject-first learning hub where any student can choose a curriculum track, start a focused study path, resume where they left off, and let parents see clear progress without exposing noisy internal scoring.

**Architecture:**
Keep the first experience extremely simple: choose a curriculum family first (NCEA / IB / Cambridge), then choose one of a small set of high-value subjects or skill areas (core science, English reading, English writing, math foundations). The system should persist session state and concept progress so students can return later at the exact point they stopped. Parent visibility should be a separate summary surface with weekly rollups, progress states, and intervention signals only. This should fit the existing accountability-first product direction in `iknow/CLAUDE.md`, especially the subject-first tutor flow and the rule that parents see progress, not raw internals.

**Tech Stack:**
- FastAPI backend
- Existing event-store / mastery-projection architecture
- Embedded HTML demo surface for now
- Existing curriculum-pack approach for subject content
- Parent summary / weekly rollup surface

---

## Product framing

This is not a generic chatbot homepage.

The first job is to help a student answer:
1. What curriculum am I on?
2. What subject do I want to work on?
3. What do I do next?
4. How do I come back later and continue?

The parent job is different:
1. What is the student working on?
2. Are they on track?
3. Where are they stuck?
4. What changed this week?

---

## Scope for the first pass

### In scope
- Curriculum choice: NCEA / IB / Cambridge
- Small curated subject list, not every course
- Core focus areas:
  - Science / 理科
  - English reading
  - English writing
  - optionally math foundations if needed
- Student progress persistence
- Resume from last active topic/session
- Parent progress dashboard
- Standard multiple-choice practice loop where appropriate
- Simple guidance that keeps the student on track

### Out of scope for now
- Full course marketplace
- Every possible subject
- Social features
- Gamification beyond the existing lightweight model
- Complex admin tools
- Open-ended chat as the main homepage
- Anything that makes the first screen feel like a settings panel

---

## Proposed user flow

### Student flow
1. Open site.
2. Choose curriculum family: NCEA / IB / Cambridge.
3. Choose a recommended subject area.
4. See “continue where you left off” if they have existing progress.
5. Start a short practice session.
6. Answer a small number of targeted questions.
7. Get immediate feedback.
8. Save progress automatically.
9. Return later and resume at the same point.

### Parent flow
1. Open parent view.
2. See weekly progress summary.
3. See subject-level status and recent movement.
4. See where the student is behind or improving.
5. See suggested next actions.

---

## Product principles

- **Subject-first, not chatbot-first.**
- **Curriculum choice before content sprawl.**
- **Few strong options beat many weak ones.**
- **Progress must persist automatically.**
- **Parents get clarity, not noise.**
- **Students need a clear next step at all times.**
- **Keep the first screen understandable in under 10 seconds.**

---

## Implementation plan

### Task 1: Define the limited subject catalog

**Objective:** Create a small curated set of curriculum/subject options for the first release.

**Files likely to change:**
- `packages/curriculum-packs/...`
- `docs/00_PROJECT_OVERVIEW.md` or a new product note if needed
- subject config / curriculum metadata files

**Deliverable:**
- Curriculum families: NCEA, IB, Cambridge
- Subject groups: science, English reading, English writing, and a small number of adjacent essentials
- A clear rule that the homepage only shows the curated subset

**Verification:**
- The available options are readable and limited
- No screen is overloaded with every course in the system

---

### Task 2: Add “resume where you left off” as a first-class student action

**Objective:** Make student progress persistent and resumable.

**Files likely to change:**
- session/orchestration layer
- event store / persistence layer
- student state model
- API endpoint for current session state

**Deliverable:**
- A student can stop a session and return later to the last active topic/question state
- The system stores the last subject, last concept, and last session checkpoint

**Verification:**
- Start a session, leave, reload, and confirm the same checkpoint is restored
- Check that progress survives app restart

---

### Task 3: Simplify the first-screen navigation

**Objective:** Make the landing experience subject-first and easy to navigate.

**Files likely to change:**
- embedded HTML surface
- API response for homepage state
- UI state handling

**Deliverable:**
- A minimal first screen with:
  - curriculum selection
  - subject selection
  - continue button / resume card
  - parent entry point
- No distracting internal jargon

**Verification:**
- New user can identify the next action immediately
- Returning user sees a visible resume path

---

### Task 4: Build a focused practice loop

**Objective:** Support standard online study interactions, but tuned to specific curriculum goals.

**Files likely to change:**
- question generation / question selection logic
- grading / answer evaluation logic
- curriculum pack content
- mastery / progress projection logic

**Deliverable:**
- Multiple-choice and short targeted questions for each curated subject area
- Feedback that nudges the student back on track
- Session events that record what was asked, answered, and mastered

**Verification:**
- A session can run end to end
- The questions match the selected curriculum/subject
- Progress updates after answers are submitted

---

### Task 5: Add parent-facing weekly progress view

**Objective:** Show parents what is happening without exposing raw student internals.

**Files likely to change:**
- parent dashboard surface
- weekly rollup / digest logic
- progress summary models

**Deliverable:**
- Subject-level status view
- Weekly trend / movement summary
- Intervention hints
- No raw mastery score leakage

**Verification:**
- Parent view shows concise weekly progress
- Student-facing internals are not visible
- Summary is understandable without explanation

---

### Task 6: Add on-track guidance

**Objective:** Help the student stay on track after each session and between sessions.

**Files likely to change:**
- session close-out logic
- next-step recommendation logic
- progress summary copy

**Deliverable:**
- A clear next action after each session
- A small amount of guidance about what to do next time
- Simple reminders of the current focus

**Verification:**
- The system always ends with a concrete next step
- Guidance is specific to the selected subject and curriculum

---

## Risks and tradeoffs

- **Too many courses too early** will make navigation feel heavy.
- **Generic chatbot framing** will weaken the learning/product identity.
- **Parent dashboard overexposure** can create noise and trust issues.
- **Resume state that is too shallow** will feel broken even if it technically works.
- **Trying to support every curriculum perfectly at once** will slow the launch.

---

## Recommended product decision

Start with:
- NCEA
- IB
- Cambridge
- A very small set of high-value subjects
- Strong persistence and resume behavior
- A parent summary that is weekly, simple, and directional

Do not expand the catalog until the resume loop and progress loop feel solid.

---

## Definition of done

- Student can pick curriculum + subject in one short flow
- Student progress is saved and resumable
- Parent can see weekly progress clearly
- The site stays simple to navigate
- The product feels like a tutor with structure, not a generic AI chat app
