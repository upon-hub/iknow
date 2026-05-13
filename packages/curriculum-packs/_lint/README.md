# Curriculum pack lint

Behavioural-outcome lint for mastery item statements. Each `mastery_items[].statement`
in a concept YAML must start with a verifiable behavioural verb (`explain`, `derive`,
`apply`, `judge`, `compute`, `contrast`, `predict`, `construct`, `critique`, `evaluate`,
`solve`, `prove`, `interpret`, `analyse`, …) — never a weasel verb (`understand`,
`be familiar with`, `know about`, `appreciate`, `grasp`, `learn about`, `be aware of`).

## Usage

```bash
# Lint one pack
uv run --project apps/api python packages/curriculum-packs/_lint/outcome_lint.py packages/curriculum-packs/ncea-l1-physics

# Lint everything
uv run --project apps/api python packages/curriculum-packs/_lint/outcome_lint.py packages/curriculum-packs

# Run tests
uv run --project apps/api pytest packages/curriculum-packs/_lint/tests
```

Exit code 0 = clean, 1 = violations, 2 = bad arguments.

## Why

See [`docs/00_PROJECT_OVERVIEW.md`](../../../docs/00_PROJECT_OVERVIEW.md) Decision Log #16
and [`docs/10_INSPIRATION_WATCHLIST.md`](../../../docs/10_INSPIRATION_WATCHLIST.md).
Inspired by `upon-hub/bloom`'s syllabus discipline: *"every learning outcome must be a
verifiable, concrete ability, not vague 'understand/familiarize with'."*

Directories whose name starts with `_` (e.g. `_drafts/`) are skipped — staging area for
work-in-progress that hasn't earned lint enforcement yet.
