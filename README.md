# EduTutor AI

A curriculum-aware learning OS for secondary students. Not a chatbot — an
accountability and progression system that uses AI as the execution layer.

**Phase A:** personal-use system for two pilot students (Y11 NCEA L1, Y9 foundation).

- Full context: [`docs/00_PROJECT_OVERVIEW.md`](docs/00_PROJECT_OVERVIEW.md)
- Strategy & viability: [`docs/06_VALUE_VIABILITY_ASSESSMENT.md`](docs/06_VALUE_VIABILITY_ASSESSMENT.md)
- **Build progress: [`docs/07_PROGRESS.md`](docs/07_PROGRESS.md)**

## Run the demo (zero infrastructure, no API key)

```bash
cd apps/api
uv sync --extra dev
uv run uvicorn edututor_api.main:app --reload --port 8000
# open http://localhost:8000
```

A two-panel demo: a student runs a graded Wave Behaviour session on the left; the
parent dashboard on the right lights up live as the concept moves
Untouched → At Risk → Consolidating → Owned. Grading works offline (set
`ANTHROPIC_API_KEY` to switch to live Claude).

See [`apps/api/README.md`](apps/api/README.md) for the full developer guide.

## Tests

```bash
cd apps/api && uv run pytest        # 27 tests, offline, no key
uv run ruff check . && uv run mypy .
```
