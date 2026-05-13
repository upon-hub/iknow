# Inspiration Watchlist

Repos and reading to track for ideas that might fold into EduTutor. **Not a TODO list** — most entries will yield nothing on any given review.

**Review cadence:** quarterly, ~30 min. Spawn the `inspiration-scout` subagent (`.claude/agents/inspiration-scout.md`) to diff each entry against `last_reviewed`. Update the row, then file a GitHub issue tagged `inspiration` for anything worth a follow-up. If a finding actually lands, record a Decision Log entry in `docs/00_PROJECT_OVERVIEW.md` — both adoptions *and* deliberate rejections.

## Active watchlist

| # | Repo / Source | Why it matters | Last reviewed | Notes from last review |
|---|---|---|---|---|
| 1 | [upon-hub/bloom](https://github.com/upon-hub/bloom) | Bloom's 2-Sigma execution: `???` inline confusion markers + behavioural-outcome syllabi + document-per-turn adaptive loop | 2026-05-11 | Initial scan. See Decision Log #16. |
| 2 | [stanfordnlp/dspy](https://github.com/stanfordnlp/dspy) | Programmatic prompt optimisation. Relevant if `llm/routing.py` outgrows hand-tuned prompts | — | — |
| 3 | [mirascope/mirascope](https://github.com/mirascope/mirascope) | Pydantic-first LLM library; could simplify `llm/client.py` typed I/O if we don't roll our own | — | — |
| 4 | [langroid/langroid](https://github.com/langroid/langroid) | Multi-agent orchestration patterns. Cross-check against our role-routing approach in `config/llm_routing.yaml` | — | — |
| 5 | [openai/evals](https://github.com/openai/evals) / [anthropics/evals](https://github.com/anthropics) | Evaluation harness patterns for the mastery-engine regression suite | — | — |
| 6 | Khanmigo public write-ups | Closest commercial analogue. Watch for published pedagogy decisions, not implementation | — | — |
| 7 | NZQA NCEA reform updates | Not a repo — the 2027–2030 transition directly drives `services/credential_schema.py`. Already tracked in Decision Log #12. | — | — |

## How to add an entry

- New row only if you can articulate the **why** in one sentence. "Looks interesting" doesn't qualify.
- Cap at ~10 entries. If adding an 11th, retire one.
- Out-of-scope: generic AI tutoring marketing pages, anything behind a paywall, anything we can't read in 15 min.

## Out: rejected from watchlist

Keep this short. Records *why* something was looked at and dropped — prevents revisiting in 3 months.

| Source | Date dropped | Reason |
|---|---|---|
| — | — | — |
