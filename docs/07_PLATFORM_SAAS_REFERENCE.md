# 2026 SaaS & Platform Reference

**Audience:** Future-me starting any new project. This is project-agnostic — pull what fits.
**Last verified:** 2026-04-30. Pricing changes; re-verify before committing.
**Coverage:** 14 categories, ~80 vendors, AU/Sydney region availability flagged.

> This doc is **research, not a recommendation**. Pick by constraints (data residency, budget, DX preference). The "1st choice" column reflects 2026 consensus among solo / bootstrap builders; your situation may differ.

> For the **EduTutor-AI–specific** deployment of this stack, see `06_CLOUD_DEPLOYMENT_GUIDE.md`.

---

## 1. How to Use This Document

1. Skim §2 (stack archetypes) to find one close to your project shape.
2. Glance at §7 (quick-pick tables) to confirm "default" choices.
3. Drill into §3 categories only when you need to make a deliberate choice — e.g., picking auth or payments specifically.
4. Re-verify pricing before committing money. SaaS pricing in 2026 is volatile.

---

## 2. Stack Archetypes

### A. Hobby / MVP (under 100 users, $0/month)

| Layer | Pick | Free tier |
|---|---|---|
| Frontend hosting | Cloudflare Pages | Unlimited bandwidth, 500 builds/mo |
| Backend | Cloudflare Workers | 100K requests/day |
| Database | Supabase Free or Neon Free | 500MB / 100 CU-hrs |
| Auth | Supabase Auth or BetterAuth (self) | 50K MAU / unlimited |
| Email | Resend | 3K emails/mo |
| LLM | Groq free tier OR Ollama Cloud free | Hobbyist limits |
| Observability | Langfuse Cloud free | 50K events/mo |

**Total cost:** $0 (just domain, ~$12/year).
**Time to first deploy:** 1-2 evenings.

### B. Indie hacker, profitability-focused (~$25/month)

| Layer | Pick | Cost |
|---|---|---|
| Frontend | Cloudflare Pages | $5/mo (Pro) |
| Backend | Fly.io | $3-5/mo |
| Database | Neon Launch | $19/mo |
| Auth | BetterAuth (self-hosted) | $0 |
| Email | Resend Hobby | $0 |
| Payments | Polar.sh (4% MoR) | $0 baseline |
| LLM | Ollama Cloud Pro | $20/mo |
| Observability | Langfuse free | $0 |

**Total cost:** ~$50/mo with LLM, ~$30/mo without.
**Trade-off:** Self-hosted auth = more DevOps; Cloudflare Workers learning curve.

### C. Bootstrapped SaaS team (2–3 people, ~$250/month)

| Layer | Pick | Cost |
|---|---|---|
| Frontend | Vercel Pro | $20/user |
| Backend | Fly.io or Railway | $30-50/mo |
| Database | Supabase Pro | $25/mo |
| Auth | Clerk | $0 (under 50K MAU) |
| Email | Resend Pro | $20/mo |
| Payments | Paddle MoR | 5% transaction fee |
| LLM | Ollama Pro + Anthropic fallback | $20 + $30-80/mo |
| Background jobs | Trigger.dev | $10/mo |
| Observability | Langfuse Core | $29/mo |

**Total infrastructure:** ~$200-300/mo + LLM variable + payments.
**At $10K MRR:** ~$1700-2700 monthly burn (17-27% gross margin).

### D. AI-heavy product / agents (with funding, $1K+/month)

| Layer | Pick | Cost |
|---|---|---|
| Frontend | Vercel Pro | $20-100/mo |
| Backend | Fly.io or Railway | $50-100/mo |
| Database | Supabase Scale | $599/mo+ |
| Workflow engine | Temporal Cloud | $100/mo+ |
| Vector DB | pgvector (free) or Turbopuffer | $0-64/mo |
| Auth | Clerk Pro or WorkOS | $99-300/mo |
| LLM gateway | Portkey or OpenRouter | $49 + 5.5% on credits |
| Observability | Langfuse Pro + Braintrust | $199 + $50/mo |
| Background jobs | Hatchet or Trigger.dev | $10-50/mo |

**Total infrastructure:** $1K-2K/mo + heavy LLM spend ($1-5K/mo).
**At $50K MRR:** ~$7K monthly burn (~14% margin) — typical for AI agent products.

---

## 3. Vendor Matrix by Category

Each entry follows: **Rationale (2026)**, **Free tier**, **First paid tier (USD)**, **AU/Sydney**, **Watch out for**.

### 3.1 Container / PaaS Hosting

#### Fly.io
**Rationale:** Global edge (35+ regions), per-second billing, scale-to-zero, excellent for low-latency apps.
**Free tier:** None. Smallest VM ~$1.94/mo.
**First paid:** Shared CPU 256MB at $1.94/mo; 1 vCPU 2GB at ~$10.70/mo.
**AU/Sydney:** ✓ syd region.
**Watch out for:** Bandwidth $0.02/GB outbound; managed Postgres deprecated — use Neon or Supabase external.

#### Railway
**Rationale:** Best DX for solo devs; excellent UI; usage-based billing.
**Free tier:** $5/mo credit (insufficient for ongoing).
**First paid:** Hobby $5/mo; usage-based after.
**AU/Sydney:** ✗ disqualified — no Sydney region.

#### Render
**Rationale:** Heroku replacement, opinionated PaaS.
**Free tier:** Auto-sleep services (90 min inactivity).
**First paid:** Starter $7/mo (512MB, 0.5 CPU).
**AU/Sydney:** ✗ disqualified — no AU region (Singapore closest).

#### DigitalOcean App Platform
**Rationale:** Simple, transparent pricing, mature platform.
**Free tier:** 3 static sites, 100GB bandwidth.
**First paid:** $5/mo (basic dyno, 512MB).
**AU/Sydney:** ✓ syd1 region.
**Watch out for:** Managed Postgres + Redis tiers expensive at small sizes.

#### Cloudflare Workers / Containers
**Rationale:** Edge-first compute, no cold starts, generous free tier, Containers (2025 launch) for full Docker workloads.
**Free tier:** 100K requests/day on Workers; Containers in beta with limited free.
**First paid:** $5/mo Workers Paid; Containers usage-based.
**AU/Sydney:** ✓ global edge including Sydney.
**Watch out for:** CPU time metered (10ms free, 50ms paid); Workers ≠ traditional servers — different mental model.

#### Vercel
**Rationale:** Best for Next.js; integrated CDN; Functions and Edge runtime.
**Free tier:** Hobby — generous for personal projects.
**First paid:** Pro $20/user/month.
**AU/Sydney:** ✓ global edge.
**Watch out for:** Egress $40-55/100GB; per-seat billing scales fast; Fluid Compute changes billing for AI streams.

#### Northflank
**Rationale:** Self-described "Vercel for backends," Kubernetes-native, multi-cloud.
**Free tier:** 3 projects, limited compute.
**First paid:** $0.000016/CPU-second usage-based.
**AU/Sydney:** ✓ via AWS/GCP region passthrough.
**Watch out for:** Smaller community than Fly.io; pricing requires careful monitoring.

#### Koyeb
**Rationale:** Serverless container hosting with global edge.
**Free tier:** 1 web service, 1 Postgres DB, 5 hours compute/month.
**First paid:** Pro $29/mo (10 users, custom domain).
**AU/Sydney:** ✗ no Sydney region currently (Frankfurt, Washington, Singapore).
**Watch out for:** Free tier compute limited; GPU pricing escalates fast.

---

### 3.2 Serverless Postgres + pgvector

#### Supabase
**Rationale:** Full BaaS — auth + DB + storage + realtime + pgvector + Edge Functions. Most beginner-friendly.
**Free tier:** 500MB DB, 50K MAU, 1GB storage, 2GB bandwidth, 500K Edge Function invocations.
**First paid:** Pro $25/mo (8GB DB, daily backups, 100GB bandwidth).
**AU/Sydney:** ✓ ap-southeast-2 (added 2023).
**Watch out for:** Free tier pauses after 7 days inactivity; expensive at scale beyond Pro; bundled paradigm = vendor lock-in.

#### Neon
**Rationale:** Serverless Postgres with branching (like Git for databases). Scale-to-zero saves money on idle projects.
**Free tier:** 100 CU-hrs/mo (doubled Oct 2025), 0.5GB storage. No CC required.
**First paid:** Launch $19/mo; Compute $0.106/CU-hr; storage $0.35/GB-mo.
**AU/Sydney:** ✓ aws-ap-southeast-2.
**Watch out for:** Compute pricing variable; egress charges after 100GB; cold start ~2s after 5 min idle.

#### Xata
**Rationale:** Serverless Postgres with built-in branching, search, and AI features.
**Free tier:** 15GB I/O + storage.
**First paid:** Usage-based, ~$25-50/mo typical.
**AU/Sydney:** ⚠ check current regions.
**Watch out for:** Smaller community than Neon/Supabase; pivoted to Postgres in 2024.

#### Turso (libSQL — note: SQLite, not Postgres)
**Rationale:** Edge SQLite with global replication; database-per-tenant at scale.
**Free tier:** 5GB storage, 100 databases, 500M row reads/mo.
**First paid:** Developer $4.99/mo (unlimited DBs, 9GB).
**AU/Sydney:** ✓ global edge replication.
**Watch out for:** Not Postgres — different SQL dialect; complex queries limited; great for edge-first multi-tenant.

#### CockroachDB Serverless
**Rationale:** Distributed SQL, Postgres wire-compatible, horizontal scaling.
**Free tier:** 1 cluster, 10 GB storage, 50M RUs.
**First paid:** Pay-as-you-go ~$1/mo per RU bundle.
**AU/Sydney:** ✓ via cloud region selection.
**Watch out for:** Different transactional semantics than vanilla Postgres; designed for multi-region, overkill for most projects.

#### PlanetScale (status check)
**Rationale:** MySQL-compatible serverless DB; pivoted to Postgres 2024.
**Free tier:** **Removed in March 2024.**
**First paid:** $39/mo minimum.
**Verdict:** Disqualified for hobby/free use.

---

### 3.3 Serverless Redis / Key-Value

#### Upstash Redis
**Rationale:** Pay-per-request, generous free tier, Sydney region.
**Free tier:** 500K commands/mo, 200GB bandwidth.
**First paid:** $0.20 per 100K commands; $0.03/GB bandwidth overage.
**AU/Sydney:** ✓ ap-southeast-2.
**Watch out for:** Bandwidth charges add up; per-100K command pricing surprising at scale.

#### Cloudflare KV / D1 / Durable Objects
**Rationale:** Edge-native KV, included with Workers.
**Free tier:** 100K reads/day, 1K writes/day.
**First paid:** $0.50/M reads, $5/M writes (with Workers Paid).
**AU/Sydney:** ✓ global edge.
**Watch out for:** Eventually consistent on KV; D1 (SQLite) is the SQL alternative; Durable Objects for stateful coordination.

#### Vercel KV (Upstash-backed)
**Rationale:** Tighter Vercel integration with Upstash under the hood.
**Free tier:** 30K commands/mo.
**First paid:** $1/mo + usage.
**AU/Sydney:** ✓ via Upstash regions.
**Watch out for:** More expensive than Upstash direct; only worthwhile for tight Vercel ecosystem fit.

#### Momento Cache
**Rationale:** Serverless cache with Redis-incompatible API; aggressive free tier.
**Free tier:** 5M operations/mo, then $1/M.
**AU/Sydney:** ✓ via AWS regions.
**Watch out for:** Not Redis-compatible; smaller ecosystem than Upstash; designed for AWS-heavy workloads.

#### DragonflyDB Cloud
**Rationale:** Modern Redis replacement, multi-threaded performance.
**Pricing:** Cluster-based, ~$25/mo minimum.
**AU/Sydney:** ✓ via AWS.
**Watch out for:** Niche use case; only worth it for high-throughput Redis workloads.

---

### 3.4 LLM API Gateways & Hosted-Model Providers

#### Ollama Cloud (Turbo)
**Rationale (2026):** Flat-rate access to many open-weight models in one API token — Llama 3.x, Qwen 2.5/3, gpt-oss, deepseek-r1, glm-4. Cheapest hosted option for projects routing across models for different roles (multi-agent setups).
**Free tier:** Limited rate, hobbyist evaluation.
**Pro tier:** ~USD $20/mo flat. **3 concurrent sessions.** All cloud models.
**Enterprise:** Higher concurrency, custom SLAs.
**AU/Sydney:** ⚠ inference runs on partner GPU clouds — region varies by model. For NZ Privacy Act: avoid sending raw PII; pseudonymise before sending.
**Watch out for:** 3-session ceiling on Pro is a real cap — design queueing into your client. Cold-load on rarely-used models. Per-model availability changes.

#### OpenRouter
**Rationale:** 300+ models, vendor-neutral pricing, pay-per-token.
**Free tier:** $0 to start, no CC initially.
**Paid:** 5.5% fee on credits (min $0.80 non-crypto); crypto 5%.
**AU/Sydney:** Global, no restrictions.
**Watch out for:** 5.5% markup compounds at scale; useful when you need a specific model not on Ollama Cloud.

#### Portkey
**Rationale:** AI gateway with caching, fallbacks, observability.
**Free tier:** Limited requests.
**First paid:** $49/mo for 100K requests; $9/100K above 100K up to 3M.
**Special:** Open-sourced gateway in March 2026 — self-host the gateway, pay for managed dashboard.
**Watch out for:** Adds infrastructure layer; useful for production AI apps with multi-provider routing.

#### Helicone
**Rationale:** LLM-specific gateway + observability.
**Free tier:** 10K requests/mo.
**First paid:** $79/mo for higher limits.
**Watch out for:** More expensive than alternatives; open-source self-hosted available.

#### Vercel AI Gateway
**Rationale:** Zero-markup routing within Vercel ecosystem.
**Free tier:** $5/mo credit per team.
**Paid:** Pass-through provider pricing.
**Watch out for:** Tied to Vercel; streaming workloads can incur high serverless billable time (30-60s streams).

#### Cloudflare AI Gateway
**Rationale:** Edge-native AI gateway, free at hobby tier.
**Free tier:** Generous, included with Workers.
**Paid:** Pass-through + small request fee.
**AU/Sydney:** ✓ global edge.
**Watch out for:** Newer, smaller feature set than Portkey/Helicone.

#### LiteLLM (self-hosted)
**Rationale:** Open-source LLM proxy, 100% free if self-hosted.
**Cost:** $0 + your container costs.
**Watch out for:** Requires hosting; no managed observability — pair with Langfuse.

#### Together AI
**Rationale:** Inference for open-weight models at competitive per-token pricing.
**Pricing:** Per-token (varies by model — Llama 70B ~$0.88/M tokens).
**AU/Sydney:** Global API.
**Watch out for:** Per-token billing not flat-rate — Ollama Pro often cheaper for steady use.

#### Groq
**Rationale:** Custom LPU inference, extremely fast.
**Free tier:** Generous rate-limited free tier (~30 RPM).
**Paid:** Per-token, very competitive.
**Watch out for:** Limited model selection (Llama, Mixtral, Whisper); free tier rate-limited.

---

### 3.5 LLM Observability

#### Langfuse
**Rationale:** Open-source, self-hostable, lowest-cost team plans.
**Free tier:** 50K units/mo (10× more than LangSmith).
**First paid:** Core $29/mo (100K units, 90-day retention, unlimited users).
**AU/Sydney:** SaaS hosted globally; self-host anywhere.
**Watch out for:** Overage $8/100K units; self-host needs DevOps effort.

#### LangSmith (LangChain)
**Rationale:** Tight LangChain integration.
**Free tier:** 5K traces, 1 workspace.
**First paid:** Plus $39/mo per seat.
**Watch out for:** Per-seat scaling — 5-person team costs $195/mo vs Langfuse $29/mo.

#### Helicone
**Rationale:** Drop-in proxy + observability.
**Free tier:** 10K requests/mo.
**First paid:** $79/mo.
**Watch out for:** Combines gateway + observability — useful or redundant depending on stack.

#### Arize Phoenix
**Rationale:** Open-source LLM observability, fully featured self-hosted.
**Free tier:** Self-host with no feature gates.
**Managed (AX):** $50/mo+ starting.
**Watch out for:** Self-host requires infra; managed AX charges per span.

#### Braintrust
**Rationale:** Best-in-class evals + tracing for LLM apps.
**Pricing:** Custom; typical $50-200/mo.
**Watch out for:** Aimed at teams running serious eval suites; overkill for simple tracing.

#### Galileo
**Rationale:** Enterprise LLM observability with hallucination detection.
**Pricing:** Enterprise contracts.
**Watch out for:** Sales-led pricing; primarily Fortune 500 buyers.

---

### 3.6 Vector Databases

#### pgvector (in your existing Postgres)
**Rationale:** No extra database to manage; production-ready HNSW index; sufficient up to ~10M vectors.
**Cost:** $0 marginal (included in Postgres compute/storage).
**Watch out for:** Doesn't scale past 10M+ vectors on small Postgres tiers; needs external embedding API.

#### Turbopuffer
**Rationale:** Object-storage-backed vectors; 94% cheaper than Pinecone at scale; proven at 2.5T vectors.
**Free tier:** Free entry plan.
**First paid:** $64/mo starting.
**Watch out for:** Newer; smaller ecosystem; API-first (no UI).

#### Pinecone
**Rationale:** Mature, managed, easy onboarding.
**Free tier:** Starter — 1 index, 100K vectors, limited QPS.
**First paid:** $70/mo+; scales to $500-1500/mo.
**Watch out for:** Storage $0.33/GB/mo, reads $16/M ops; expensive at scale.

#### Qdrant Cloud
**Rationale:** Open-source self-hosted or managed.
**Free tier:** Limited managed cluster.
**First paid:** $0.014/hr/node (~$10/mo baseline managed).
**Self-hosted:** $20-40/mo on DO.
**Watch out for:** Managed 3× cost vs self-hosted.

#### Weaviate Cloud
**Rationale:** Hybrid search (BM25 + dense) included.
**Free tier:** Shared cluster, limited storage.
**First paid:** Flex $45/mo + $0.095/M dimensions.
**Watch out for:** Dimension-based pricing requires understanding embedding model output sizes.

#### Chroma Cloud
**Rationale:** Developer-focused vector DB, 2024 cloud launch.
**Free tier:** Generous developer tier.
**First paid:** Usage-based.
**Watch out for:** Newer managed offering; mature as self-hosted.

---

### 3.7 Authentication

#### Clerk
**Rationale:** Best DX; pre-built React/Next.js components; fastest integration.
**Free tier:** 50K MAU (raised from 10K in 2026).
**First paid:** Pro $99/mo with SSO/SAML.
**Watch out for:** $825/mo at 50K+ users; vendor lock-in via proprietary components.

#### BetterAuth
**Rationale:** MIT, self-hosted, most comprehensive TypeScript auth (26K+ stars). 2FA, passkeys, organizations, RBAC built-in.
**Cost:** $0 self-hosted.
**Watch out for:** No managed offering yet; smaller ecosystem than Clerk.

#### WorkOS
**Rationale:** Purpose-built B2B SaaS auth (SSO/SCIM); enterprise-friendly.
**Pricing:** SSO/SCIM $125/connection/mo (volume discounts to $80); user mgmt free up to 1M MAU then $2,500/M.
**Watch out for:** Expensive multi-tenant — 50 enterprise customers ≈ $6.6-11K/mo.

#### Auth0
**Rationale:** Mature, enterprise-grade, broad protocol support.
**Free tier:** 7K MAU.
**First paid:** B2C Essentials $35/mo (1K users); scales steeply.
**Watch out for:** Very expensive at scale — Okta-owned pricing model.

#### Supabase Auth
**Rationale:** Bundled free with Supabase.
**Free tier:** 50K MAU (Supabase free).
**First paid:** Included with Supabase Pro $25/mo.
**Watch out for:** Tied to Supabase; less polished than Clerk.

#### Kinde
**Rationale:** Solid mid-tier alternative.
**Free tier:** 10,500 MAU.
**First paid:** Pro $25/mo.
**Watch out for:** Smaller ecosystem.

#### Stack Auth
**Rationale:** Open-source, self-hosted, Clerk-like DX.
**Cost:** $0 self-hosted; managed tier in 2026.
**Watch out for:** Newer than BetterAuth.

#### Logto
**Rationale:** Open-source OIDC provider.
**Cost:** $0 self-hosted.
**Watch out for:** OIDC-focused; less SaaS-style DX.

---

### 3.8 Email (Transactional)

#### Resend
**Rationale:** Developer-first, modern API, largest free tier.
**Free tier:** 3K emails/mo.
**First paid:** Pro $20/mo (50K emails).
**Watch out for:** Overage $0.90/1K; young company.

#### Postmark
**Rationale:** Best-in-class deliverability.
**Free tier:** 100 emails/mo (trial).
**First paid:** $15/mo (10K); $55/mo (50K).
**Watch out for:** Tiny free tier; reputable for transactional only (not marketing).

#### SendGrid (Twilio)
**Rationale:** Enterprise standard.
**Free tier:** **Removed May 2025.** Now paid-only.
**First paid:** Essentials $19.95/mo (50K).
**Watch out for:** Don't use for new projects unless need Twilio integration.

#### AWS SES
**Rationale:** Cheapest at scale.
**Pricing:** $0.10 per 1K emails.
**Watch out for:** Sandbox restrictions until production approval; deliverability requires reputation work.

#### Mailgun
**Rationale:** Stable, no price increases since 2018.
**Free tier:** 5K emails/mo.
**First paid:** Foundation $35/mo (50K).
**Watch out for:** Dedicated IPs $59/mo extra.

#### Loops
**Rationale:** Modern email + marketing automation.
**Free tier:** 1K subscribers.
**First paid:** $49/mo (10K subscribers).
**Watch out for:** Targets product email + marketing combined; single-purpose transactional cheaper elsewhere.

---

### 3.9 Payments / Billing

#### Stripe
**Rationale:** Most flexible, largest ecosystem.
**Pricing:** 2.9% + 30¢ per transaction.
**Watch out for:** You handle global tax compliance (Stripe Tax adds 0.5%); at $50K revenue ≈ $1480 + tax complexity.

#### Paddle (Merchant of Record)
**Rationale:** Handles all global tax + compliance.
**Pricing:** 5% + 50¢; sales tax included for 200+ jurisdictions.
**Watch out for:** Higher % but no tax engineering; at $50K ≈ $2530 all-in.

#### Lemon Squeezy
**Rationale:** Indie-friendly MoR.
**Pricing:** 5% + 50¢ (matches Paddle).
**Status:** Acquired by Stripe 2024; long-term direction unclear.
**Watch out for:** May be deprecated in favor of Stripe Managed Payments.

#### Polar.sh
**Rationale:** GitHub-native, lowest MoR cut.
**Pricing:** 4% + 40¢; +1.5% international, +0.5% subscriptions.
**Watch out for:** Routes through Stripe for payouts — true cost includes Stripe payout fees.

#### Orb
**Rationale:** Usage-based billing infrastructure.
**Pricing:** Custom (volume-based).
**Watch out for:** Designed for $10M+ ARR; overkill for MVP.

---

### 3.10 Background Jobs / Workflows

#### Trigger.dev
**Rationale:** Cheapest entry; serverless-native; open-source self-hosted.
**Free tier:** Generous developer tier.
**First paid:** $10/mo.
**Watch out for:** Newer; smaller ecosystem than Inngest.

#### Inngest
**Rationale:** Mature, function-step billing.
**Free tier:** 50K runs/mo.
**First paid:** $75/mo starting.
**Watch out for:** 7.5× Trigger.dev at entry tier.

#### Hatchet
**Rationale:** Open-source, growing 2026.
**Pricing:** Freemium + invite-only cloud (as of 2026-04).
**Watch out for:** Pricing unclear; verify before adopting.

#### Temporal Cloud
**Rationale:** Most powerful workflow engine, durable execution.
**First paid:** Essentials $100/mo or 5% consumption.
**Watch out for:** Min $100 even with light usage; complex for simple jobs.

#### Cloudflare Queues
**Rationale:** Edge-native job queue; integrates with Workers.
**Free tier:** Included with Workers Paid.
**Paid:** $0.40/M operations.
**Watch out for:** Tied to Cloudflare; simpler model than Trigger/Inngest.

---

### 3.11 Frontend Hosting

#### Vercel
**Rationale:** Best for Next.js; integrated AI/Edge.
**Free tier:** Hobby — generous.
**First paid:** Pro $20/user/mo.
**Watch out for:** Egress overages $40-55/100GB; per-seat scaling.

#### Cloudflare Pages
**Rationale:** Cheapest cost-conscious option; unlimited bandwidth free.
**Free tier:** Unlimited bandwidth, 500 builds/mo.
**First paid:** $5/mo (5K builds).
**Watch out for:** Build minutes can be tight at $5 tier.

#### Netlify
**Rationale:** Mature, broad framework support.
**Free tier:** 100GB bandwidth/mo.
**First paid:** Starter $15/member/mo.
**Watch out for:** Per-member billing.

---

### 3.12 CDN / Edge

#### Cloudflare (Workers, R2, KV, Pages)
**Rationale:** Best-in-class edge platform; aggressive free tiers.
**Free tier:** 100K Worker requests/day.
**First paid:** Workers Paid $5/mo unlimited.
**AU/Sydney:** ✓ global edge.
**Watch out for:** CPU time metered; tight integration locks you to Cloudflare ecosystem.

#### Fastly
**Rationale:** Premium CDN with Compute@Edge.
**Free tier:** $50 credit trial.
**First paid:** $50/mo min (usage) or $1500/mo flat.
**Watch out for:** $50 minimum is high for hobby; Compute@Edge separately billed.

#### Bunny CDN
**Rationale:** Cheap egress-focused CDN.
**Pricing:** $0.01/GB.
**Watch out for:** Less full-featured than Cloudflare; CDN-only, no compute.

---

### 3.13 File Storage

#### Cloudflare R2
**Rationale:** **No egress fees** — game-changer for data-heavy apps. S3-compatible.
**Free tier:** 10GB storage, 1M Class A ops, 10M Class B ops/mo.
**First paid:** $0.015/GB storage + per-op fees.
**Watch out for:** Class A vs B ops requires understanding; rest is straightforward.

#### AWS S3
**Rationale:** Standard, broadest ecosystem.
**Free tier:** 5GB storage, 20K GET, 2K PUT/mo (12 months).
**Paid:** $0.023/GB storage + $0.09/GB egress.
**Watch out for:** Egress fees devastate ROI at scale; R2's free egress wins.

#### Backblaze B2
**Rationale:** Cheapest object storage with egress (still cheap).
**Free tier:** 10GB storage, 1GB/day download.
**Paid:** $6/mo per TB; $0.006/GB egress.
**Watch out for:** Smaller ecosystem; less S3 tooling parity than R2.

#### Tigris
**Rationale:** Globally distributed S3-compatible storage on Fly.io infrastructure.
**Pricing:** Usage-based, competitive.
**Watch out for:** Newer; tied to Fly.io ecosystem.

---

### 3.14 Search

#### Meilisearch Cloud
**Rationale:** Simple fixed pricing; no per-search fees.
**Free tier:** 14-day trial.
**First paid:** Build $30/mo; Pro $300/mo.
**Watch out for:** Trial-only free tier.

#### Typesense Cloud
**Rationale:** Open-source self-hostable; managed cluster pricing.
**Free tier:** Self-host free; cloud trial.
**First paid:** ~$30/mo cluster.
**Watch out for:** Cluster-based, not usage-based.

#### Algolia
**Rationale:** Most polished search UX; enterprise standard.
**Free tier:** 10K searches, 1M records/mo.
**First paid:** Build $0.50/1K searches; Grow $550/mo.
**Watch out for:** **Extremely expensive at scale** — 10M searches = $5K/mo.

#### pgvector + Postgres FTS
**Rationale:** $0 if you have Postgres; covers 80% of search needs.
**Watch out for:** Tuning required; doesn't match Algolia/Meilisearch UX out of the box.

---

## 4. Infrastructure-as-Code Frameworks

### Terraform (HashiCorp)
**Status 2026:** Most teams' default. Cloud-agnostic, largest provider ecosystem.
**Best for:** Multi-cloud, platform engineering teams, stable infrastructure.
**Watch out for:** Steeper learning curve; state management complexity.

### AWS CDK
**Status 2026:** Major 2025 features (CDK Toolkit Library, CDK Refactor, CDK Mixins) closed gap with Terraform for AWS-only teams.
**Best for:** AWS-native infra; TypeScript/Python teams.
**Watch out for:** AWS-only lock-in.

### SST (Serverless Stack Toolkit)
**Status 2026:** AWS Lambda-focused; uses Pulumi backend; faster iteration than CDK.
**Best for:** Solo devs deploying TypeScript serverless apps to AWS.
**Watch out for:** AWS-only.

### Pulumi
**Status 2026:** Multi-cloud, real programming languages (TS/Python/Go). Less ecosystem than Terraform.
**Best for:** Teams who hate HCL.
**Watch out for:** Smaller community than Terraform.

### Bicep (Azure)
**Status 2026:** Azure-only, terse DSL for ARM templates.
**Best for:** Azure-native infra.
**Watch out for:** Azure-only.

---

## 5. 2026 Trends & Emerging Patterns

### AI-native SaaS architecture
Products designed with AI agents as core, not bolt-on. Stack: Next.js + pgvector + Langfuse + Trigger.dev. Launch timeline 2-12 weeks vs 6-18 months traditional. 83% of AI-native SaaS use usage-based pricing.

### Edge-first by default
Cloudflare Workers, Vercel Edge, Turso becoming defaults for new projects. Sub-100ms latency, zero cold starts, AI gateway built-in. Cost can be very low (free tier) or surprisingly high (egress on streaming).

### Open-source auth going mainstream
BetterAuth (26K stars MIT) challenging Clerk dominance. Self-hosted auth no longer scary. Logto/Stack Auth as alternatives. Saves $99-825/mo for projects with > 50K MAU.

### Vector DB consolidation
pgvector winning the long tail; dedicated vector DBs only for 10M+ vector workloads. Turbopuffer capturing the scale-up market with 94% cost reduction vs Pinecone.

### Database-per-tenant via Turso libSQL
True isolation at $4.99/mo for 1000+ tenant DBs. Enables multi-tenant SaaS without traditional shared-DB scalability issues.

### Consumption-based pricing as default
AI products naturally trend usage-based. Orb (enterprise) and Polar.sh (creator) becoming standard billing infrastructure. Lower CAC due to reduced buyer friction.

### Hybrid LLM strategies
Multi-provider routing (Ollama Cloud + OpenRouter + Anthropic fallback) replacing single-vendor lock-in. Models swap by role, not vendor — config-driven routing layers like Portkey, LiteLLM, Vercel AI Gateway.

---

## 6. AU/Sydney Regional Availability Quick Reference

| Category | Recommended | Sydney Support | Notes |
|---|---|---|---|
| PaaS | Fly.io | ✓ syd | Disqualified: Railway, Render, Koyeb |
| Postgres | Supabase | ✓ ap-southeast-2 | Neon also has Sydney via AWS |
| Redis | Upstash | ✓ Sydney endpoint | Cloudflare KV is global edge |
| LLM | Ollama Cloud | ⚠ partner GPU clouds | Pseudonymise PII before send |
| Frontend | Vercel/CF Pages | ✓ global edge | Both fine for AU users |
| Storage | Cloudflare R2 | ✓ global | Free egress benefits AU users |
| Auth | Clerk | ✓ global SaaS | No latency issues |
| Email | Resend | ✓ global | ~50ms to AU from US relay |
| Payments | Paddle | ✓ AU support | Stripe also has AUD direct |
| Search | Meilisearch | ✓ global | Standard |
| Vector DB | pgvector / Turbopuffer | ✓ via underlying DB | pgvector wins for AU residency |
| Observability | Langfuse | ✓ global SaaS | Self-host for strict residency |
| Jobs | Trigger.dev | ✓ global | Standard SaaS |
| CDN | Cloudflare | ✓ Sydney edge POP | Best AU performance |

**Disqualified for AU data residency projects:** Railway, Render, Koyeb (limited regions).

---

## 7. Quick-Pick Tables

### Best-of-category (default 2026 picks)

| Category | 1st Choice | 2nd Choice | Budget Pick |
|---|---|---|---|
| PaaS | Fly.io | DigitalOcean App Platform | Cloudflare Workers free |
| Postgres | Supabase (Sydney) | Neon | Turso (SQLite) |
| Redis/KV | Upstash | Cloudflare KV | Momento free |
| LLM (flat-rate hosted) | **Ollama Cloud Pro** | OpenRouter (per-token) | Groq free |
| LLM (frontier quality) | Anthropic Claude | OpenAI | Gemini |
| LLM observability | Langfuse | LangSmith | Arize Phoenix (OSS) |
| Vector DB | pgvector (in Postgres) | Turbopuffer | Qdrant self-host |
| Auth | Clerk | BetterAuth | Supabase Auth |
| Email | Resend | Postmark | Mailgun |
| Payments | Paddle MoR | Polar.sh | Stripe |
| Background jobs | Trigger.dev | Inngest | Cloudflare Queues |
| Frontend | Vercel | Cloudflare Pages | Netlify |
| CDN/Edge | Cloudflare | Fastly | Bunny CDN |
| File storage | Cloudflare R2 | Backblaze B2 | AWS S3 |
| Search | Meilisearch | Typesense | pgvector FTS |
| IaC | Terraform | Pulumi (TS/Py) | Bicep (Azure-only) |

### Disqualified or downgraded in 2026

| Vendor | Status | Reason |
|---|---|---|
| Railway | ✗ no AU | Disqualified for NZ/AU residency projects |
| Render | ✗ no AU | Same as Railway |
| Koyeb | ✗ no AU | Same |
| PlanetScale free tier | ✗ removed 2024 | $5/mo minimum now |
| SendGrid free tier | ✗ removed May 2025 | Paid-only |
| Auth0 hobby | ⚠ expensive at scale | Use Clerk or BetterAuth |
| Pinecone hobby | ⚠ very expensive at scale | Use pgvector or Turbopuffer |

---

## 8. Cost Archetypes — Realistic Monthly Burn

### Personal / hobby (<100 users, $0/mo)
Supabase free + Vercel/Cloudflare Pages free + Clerk free + Resend free + Langfuse free. Just the domain ($12/year).

### Indie hacker, profitability-focused (~$30-50/mo)
Cloudflare Pages $5 + Fly.io $5 + Neon $19 + BetterAuth self-host + Resend free + Polar.sh + Langfuse free + Ollama Cloud Pro $20.

### Bootstrapped SaaS team ($150-300/mo + LLM)
Vercel Pro $20 + Fly.io $50 + Supabase Pro $25 + Clerk free + Resend Pro $20 + Trigger.dev $10 + Langfuse Core $29 + Ollama Pro $20. At $10K MRR ≈ $1700-2700 monthly burn (17-27% gross margin).

### AI-heavy product / agents ($1K-2K/mo + LLM)
Vercel Pro + Fly.io large + Supabase Scale + Temporal Cloud + Langfuse Pro + Braintrust + multi-LLM gateway + WorkOS or Clerk Pro. At $50K MRR ≈ $7K monthly burn (~14% margin).

---

## 9. Sources & Last Verified

This document compiles publicly available pricing and feature data from vendor websites and 2025-2026 comparison reviews. Specific sources include:

- Fly.io: https://fly.io/pricing
- Supabase: https://supabase.com/pricing
- Neon: https://neon.com/pricing
- Upstash: https://upstash.com/pricing
- OpenRouter: https://openrouter.ai/pricing
- Ollama Cloud: https://ollama.com/pricing
- Langfuse: https://langfuse.com/pricing
- Cloudflare: https://cloudflare.com/plans
- Vercel: https://vercel.com/pricing
- Clerk: https://clerk.com/pricing
- BetterAuth: https://better-auth.com
- Resend: https://resend.com/pricing
- Paddle: https://paddle.com/pricing
- Polar.sh: https://polar.sh/pricing
- Trigger.dev: https://trigger.dev/pricing
- Cloudflare R2: https://developers.cloudflare.com/r2/pricing/
- Pinecone: https://pinecone.io/pricing
- Turbopuffer: https://turbopuffer.com

**Last verified:** 2026-04-30. **Re-verify before committing money.** Free tier limits and pricing change frequently — particularly for newer SaaS (Ollama Cloud, BetterAuth, Polar.sh, Turbopuffer).

---

## 10. Decision Heuristics

When stuck choosing, apply these in order:

1. **Data residency hard-blocks** trump everything. If AU residency is required, eliminate Render/Railway/Koyeb immediately.
2. **Free tier covers your first 6 months?** Take it. Scale-up problems are good problems.
3. **Predictable flat-rate beats variable per-token at the same expected cost.** Ollama Pro $20 beats $20-30 OpenRouter variable for steady use.
4. **Open-source self-hostable means you can leave anytime.** Discount lock-in risk for BetterAuth/Langfuse/Phoenix.
5. **One vendor or many?** Bundle (Supabase) for fast MVP. Best-of-breed once you know the bottleneck.
6. **AU/NZ B2B sales?** Pick vendors with NZ Privacy Act / Australian Privacy Principles DPAs. Azure / AWS / Cloudflare all have these. Smaller vendors may not.
7. **Migration cost is real.** Picking a "cheaper Phase A" you migrate from in 12 months may net cost more than starting on Phase B today. Estimate switching cost up front.
