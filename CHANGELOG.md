# Changelog

All notable changes to the iKnow project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---
## [Unreleased] - 2026-07-09

### Removed — Obsolete GitHub/Fly deploy automation
- Removed `.github/workflows/ci.yml`, `.github/workflows/deploy.yml`, and root `fly.toml`; Fly.io is no longer the deployment path.
- Updated docs to state GitHub Actions CI/deploy is intentionally disabled and deployment is handled by the forecast VM Docker/Caddy/Cloudflare path.

### Added — Vision Support (Azure Foundry gpt-5-nano)
- **POST /api/vision endpoint** (commit 7181415) — accepts image upload, base64-encodes, sends to Azure Foundry gpt-5-nano ($0.05/1M tokens) for analysis. Returns {analysis, model}. 100x cheaper than GPT-5.5 for image tasks.
- **AzureVisionClient** in llm/client.py — lazy-imported AzureOpenAI SDK, sends image_url multimodal content. Follows existing Protocol-based pattern.
- **build_vision_client()** in llm/provider.py — reads AZURE_FOUNDRY_API_KEY + AZURE_FOUNDRY_BASE_URL from env.
- **Config** (config.py) — added azure_foundry_api_key, azure_foundry_base_url, azure_foundry_vision_model (default: gpt-5-nano).
- **docker-compose.yml** — passes AZURE_FOUNDRY env vars to container.
- **Health endpoint** now reports vision status.

### Infrastructure — Model Routing
- Text/reasoning stays on gpt-5.5 ($5/1M), image evaluation uses gpt-5-nano ($0.05/1M)
- gpt-4o-mini deprecated — gpt-5-nano is the replacement for cheap vision tasks

---

## [Unreleased] - 2026-07-08

### Deployment
- **Live at https://iknow.co.nz** — deployed on forecast-vm (192.168.129.8) via Docker container on port 8001
- **Cloudflare Tunnel** configured for HTTPS termination (tunnel ID: 4c99da51)
- **Caddy reverse proxy** routes by hostname (iknow.co.nz → localhost:8001)
- **Health endpoint** (`/api/health`) returns 200, confirms 3 curriculum packs loaded

---

## [0.4.0] - 2026-06-30

### Added
- **Multi-curriculum support** (commit d5b2edc) — generalized GradeBand to be data-driven, added credential_schema field, built pack registry with `GET /api/packs` and `GET /api/packs/{pack_id}` endpoints, created Cambridge A-Level Physics Mechanics and IB Physics Measurements packs, parameterized marking prompts by curriculum system
- **Complete auth system** (commit 4152222) — register/login/logout with argon2 password hashing, JWT session cookies, role-based access control (parent/student), SQLite storage via aiosqlite, wired into existing FastAPI app. 42 tests pass (38 original + 4 new auth tests)
- **OpenAI LLM provider** (commit 75d26f8) — new `OpenAIClient` implementing the `LLMClient` Protocol, multi-provider selection in `build_llm()`, lazy-imported `openai.AsyncOpenAI`. Marking pipeline unchanged (Protocol-based design)
- **SaaS productisation blueprint** (commit 4634a1a) — S1-S7 increment plan (Postgres+auth → multi-curriculum → digest email → credit ledger → analytics)

### Fixed
- **Logout endpoint return type** (commit dbeb6d2) — fixed `KeyError: None` in uvicorn's STATUS_LINE lookup by changing return type from Response to None

---

## [0.3.0] - 2026-06-29

### Added
- **Switchable Student/Parent UI modes** (commit 392927b) — single-page demo with CSS toggle between student and parent panels
- **Two-panel layout explanation** (commit f34bf6a) — on-screen guidance for the demo layout
- **Rebrand: EduTutor AI → iKnow** (commit 9d1e64d) — renamed project, updated branding throughout

---

## [0.2.0] - 2026-06-28

### Added
- **CI/CD auto-deploy to Fly.io** (commit d82ea97) — GitHub Actions workflow triggers on push to main
- **Fly.io deploy config** (commit 60b27e2) — Sydney region (NZ data residency), force_https, persistent volume, auto-stop/start machines
- **Cloud deploy paths** (commit 1306736) — DigitalOcean Sydney + Azure Container Apps deployment scripts and docs
- **Ubuntu deploy script + NZQA data ingestion kit** (commit a4493b4)

### Fixed
- **Fly.io app name** (commit bbe86f8) — renamed to `iknownz`
- **Fly.io health check** (commit 2bd8560) — fixed TOML array format

---

## [0.1.0] - 2026-06-27

### Added
- **Phase 2: Parent rollup + digest** (commit b57be0d) — categorical state tracking (Owned/Consolidating/At Risk/Untouched), weekly readiness, concept grid, digest preview
- **Runnable MVP demo** (commit 7d06c0f) — plain HTML + vanilla JS UI served by FastAPI, zero-infra, works without API key using offline heuristic grader
- **Build progress tracker + root README** (commit 363497c)
- **NCEA L1 Physics Waves curriculum pack** — pack.yaml, rubric.yaml, exemplars.yaml, gold_set.yaml with 5 criteria, 7 exemplars, 14 gold items

### Architecture
- **Python 3.12 / FastAPI / Pydantic v2 / async** backend
- **LLMClient Protocol** — clean boundary between business logic and LLM SDKs. AnthropicClient (real) + HeuristicLLMClient (offline) + StubLLMClient (test)
- **Two-call marking pipeline** — extract rubric evidence (Haiku) → assign band anchored on exemplars (Sonnet)
- **Curriculum pack system** — data-not-code YAML packs loaded by `CurriculumPack` Pydantic model
- **JSONL event store** — async interface, student session tracking
