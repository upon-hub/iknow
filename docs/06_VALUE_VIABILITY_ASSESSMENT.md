# EduTutor AI — Value Position & Viability Assessment

**Author:** External-lens review (critical, theory-led)
**Date:** 2026-05-30
**Status:** Decision-support document. Not a living doc — a point-in-time audit.
**Question it answers:** Is the value position real? Continue or drop? What does it cost ongoing? How far can it go? What would a Big-4 / VC due-diligence team say about it as an infant project?

> 中文执行摘要见文末 `§ 中文版`。英文为主体分析，中文为决策摘要 + 关键论点对照。

---

## 0. The one question that decides everything

> *"If a student can just open Claude/GPT/Gemini and talk to it directly, what is the value of this system?"*

This is the correct question and it must be answered without flinching, because the honest answer reframes the entire business.

**The tutoring turn is a commodity. It is not, and will never be, the defensible value.** Frontier labs are actively moving *into* the tutoring use-case (ChatGPT Study Mode, Gemini Guided Learning, Khanmigo). Any value you build that lives *inside the conversation* will be replicated by the model vendor — who is simultaneously your supplier and your competitor. Building tutoring quality is **riding a curve you don't own.**

So the value cannot be "we tutor better." It has to be the things a stateless chatbot structurally **cannot and will not** do:

| Layer | Does a raw chatbot do this? | Defensibility | Verdict |
|---|---|---|---|
| Tutoring turn (explain, hint, mark one answer) | **Yes** — natively, free, improving monthly | None | **Commodity. Do not compete here.** |
| Longitudinal mastery state (event-sourced, decay, spaced retest, multi-surface verification) | No — chat memory is shallow & per-thread | Medium (data + method) | **Retention hook** |
| Curriculum-anchored marking vs *actual* NZQA/CIE rubric & exemplars | No — hallucinates grade boundaries | Medium (data asset) | **Trust hook** |
| Parent accountability (categorical weekly rollup, never raw logs) | No — parents won't read chat logs | Medium (product) | **Willingness-to-pay** |
| Multi-year pathway / doors-open across NZ + AU Go8, ATAR tables, NCEA reform schema versioning | **No — nobody does this well** | **High (data + domain + maintenance)** | **The actual moat** |

**The sharpest possible value statement:**

> **EduTutor is not a tutor. It is the accountability-and-pathway layer that sits on top of commodity AI tutoring. Don't sell the tutor — sell the proof and the path.**

Your own Decision Log (#1, #8) already encodes this instinct. It is correct. The strategic error to avoid is *believing it and then spending your scarce hours improving the tutoring turn anyway.*

---

## 1. Jobs-to-be-Done: what is the parent actually buying?

The customer is the **paying parent**, the user is the **student** — classic dual-sided EdTech tension. Three distinct jobs:

1. **"Stop the bleeding / give me visibility."** Today the parent spends $500–1,000/month on tutors and gets *term reports* — i.e. flies blind for 10 weeks at a time. The job is **anxiety reduction through visibility**, not pedagogy. This is your wedge. It is emotionally urgent and underserved.
2. **"Don't let my kid close a door they'll want later."** The doors-open layer. This job is *latent* — most parents don't know to ask for it until shown. High value once surfaced, low spontaneous demand. This is your differentiator but also a *demand-creation* problem (you must teach the market the job exists).
3. **"Get the grade up."** Outcome. The hardest to prove, the slowest to materialise, and the one where you compete most directly with human tutors and the free chatbot.

**Critical read:** The project's daily product (tutoring) serves Job 3 (hard to prove). The defensible product (pathway) serves Job 2 (latent demand). The *emotionally urgent, immediately payable* Job 1 (visibility/accountability) is served by the **parent dashboard** — which the roadmap treats as Phase 2, a "trust signal," rather than as a potential standalone product. **That may be the mispriced asset in this whole plan.**

---

## 2. Moat analysis (Porter-ish, brutal version)

- **Supplier power: extreme and structurally hostile.** Your core capability is rented from Anthropic, who is also building tutoring. Mitigated only partially by your multi-provider routing. You will never have pricing power over your single largest input, and your supplier can ship a feature that vaporises a chunk of your value overnight.
- **Threat of substitutes: maximal.** The substitute is *free and one click away* (the chatbot itself), plus incumbent tutors, plus Khan/MagicSchool/Synthesis/Squirrel.
- **Barriers to entry on the tutoring layer: ~zero.** Anyone with an API key.
- **Barriers to entry on the pathway/credential-intelligence layer: genuinely high.** Ingesting and *maintaining* 8 ATAR conversion tables, NCEA reform schema versioning across 2027–2030, HSFY-vs-Med modelling, UCAT gating — this is tedious, local, high-trust, and changes yearly. **This is the only part of the system a competitor cannot clone in a weekend.** It is also the part with the least glamour and the most ongoing OpEx.
- **Switching costs: build over time.** Longitudinal mastery history is sticky *if* the parent trusts it. Trust is the entire ballgame.

**Conclusion:** The moat is *not* the AI. The moat is **NZ/AU credential-pathway intelligence + a trusted longitudinal record.** Everything else is a wrapper. The founder's fear of "being a wrapper" is well-founded for the tutoring layer and misplaced for the pathway layer.

---

## 2.5 Competitive reference point — Koji (by Brilliant)

Koji is the sharpest current example of a *differentiated* tutoring-layer product, and it is instructive precisely because it confirms this document's central thesis.

**What it actually is (the buried fact):** Koji is built by **Brilliant.org** (founder Sue Khim) — not a scrappy "MIT/Harvard" startup. The pedagogy headline (Socratic, "never gives the answer", proactive, screen-aware, graphical annotation) is real and good. But the capability that *cannot be cloned in a weekend* — "reaching into the lesson", highlighting, annotating a graph, injecting an intermediate question — works **only because Koji operates inside Brilliant's own ~decade-old library of hand-built interactive lessons.** It explicitly "stays on topic" and refuses anything outside Brilliant's course material.

**The lesson for EduTutor:**
1. **Koji is *not* a wrapper — but its moat is Brilliant's proprietary interactive content, NOT the AI.** This is the exact pattern this doc argues for: the defensible asset is the *substrate the AI manipulates*, never the AI turn itself. Brilliant's substrate = interactive STEM lessons. EduTutor's substrate = NZ/AU credential-pathway intelligence + longitudinal mastery record. Different substrate, same principle.
2. **The Socratic "won't give answers" behaviour is table stakes, not a moat.** ChatGPT Study Mode and Gemini Guided Learning already do Socratic refusal; Koji does it too. EduTutor's three-hurdle (Solve/Explain/**Transfer**) is a more rigorous version of the same idea — but pedagogy is a *necessary feature, not a differentiator.* Do not mistake good pedagogy for defensibility.
3. **Koji is in a different market, and pointedly absent from EduTutor's defensible layers.** It is global, English, STEM-enrichment, consumer-subscription, tied to *no* national exam. It has **no exam-rubric marking, no parent accountability against a school qualification, no multi-year pathway/doors layer, and no credential-schema engine.** It deliberately won't even look outside its own lessons. So Koji competes for the *tutoring turn EduTutor should already be ceding* — and does **not** compete on accountability or credential-pathway, which remain open ground.
4. **The real warning it sends:** the *interaction bar* for tutoring is rising fast (multimodal, proactive, graphical, screen-aware) and a solo founder cannot out-build Brilliant or the frontier labs here. **Therefore: do not build a tutoring surface to compete with Koji. Ride frontier models for the turn, and architect EduTutor so it could sit *on top of* best-in-class engines (even integrate Brilliant/Koji-class tools) as the accountability + pathway layer over whoever provides the tutoring.**

**Could Brilliant expand down into EduTutor's territory?** Possible, but structurally unlikely: per-country credential intelligence (NCEA, NCEA reform 2027–2030, 8 AU ATAR tables, HSFY/UCAT gating) is low-glamour, low-TAM-per-market, high-maintenance local work that a global venture-scale consumer brand is poorly motivated to do. That mismatch is *why* the credential moat survives. Koji's existence strengthens, not weakens, the §0/§2 conclusion.

---

## 3. Market sizing — the uncomfortable arithmetic

- **NZ is too small to be a venture business on its own.** ~5M people, Scholarship cohort is low single-digit thousands/year, total NZ secondary ≈ 300k students. Even capturing a generous slice at $249/month, the NZ-only SAM is **single-digit $millions ARR ceiling.** That is an excellent *lifestyle/cashflow business* and a *non-starter for institutional VC.*
- **Scale requires curriculum breadth** (AU state curricula, IB, A-Level, UK, eventually Asia). But each curriculum is a **separate, perpetually-maintained content + credential data asset.** Breadth multiplies your single largest OpEx line. This is the **textbook-publisher trap**: revenue scales linearly with markets, but so does maintenance cost. No software-style zero-marginal-cost scaling on the content side.
- **The honest TAM framing:**
  - *Lifestyle business (NZ + a bit of AU, founder-led):* very achievable, $200k–$2M ARR, fundable by revenue.
  - *Venture-scale ($50M+ ARR):* requires either (a) cracking curriculum-pack production cost via automation, or (b) repositioning the pathway layer as a thin, broad, high-margin product (see §7), or (c) a B2B2C school/government channel. None proven.

---

## 4. The efficacy problem — your single biggest credibility risk

Phase A's validation design has a **fatal confound and the docs half-admit it:**

- **n = 2, and they are the founder's own children.** A motivated parent running *any* structured intervention will see improvement. M5→E7 movement proves nothing about the *system* versus the *attention.*
- The roadmap's mitigation ("concept-level granularity gives causal evidence") is **weak.** Granular tracking of an improvement that would have happened anyway is still not causal evidence. You're measuring precisely; you're not measuring *counterfactually.*
- **Fix (cheap, do it):** designate a **held-out concept cluster** the system deliberately does *not* teach, and compare trajectory. Or alternate concepts on/off. Even with n=2 this gives you a within-subject counterfactual, which is infinitely more credible than "he got better."

**And the deeper technical existential risk: marking reliability.** The entire "marks against the *actual* exam rubric" pitch dies the first time a parent catches the system grading an E-level answer wrong. Phase 1 sets an 80% alignment exit bar — **80% is a trust-killer for a high-stakes academic product.** A wrong grade on your own kid's mock erodes the founder's trust; a wrong grade on a paying customer's kid ends the company. **Marking reliability must be a hard pass/fail gate against a human-graded gold set, not a risk line-item.**

---

## 5. How technology / society / assessment is changing — and why it cuts both ways

The founder is right that this is the deep question. Frame it as **tailwind vs. tail-risk:**

**Tailwind (this is real and favours the project):**
As AI drives the marginal cost of *producing an answer* to zero, scarcity migrates to two things: **(a) verified human capability** ("can this person actually *do* it, unaided?") and **(b) navigation of credential systems that are themselves in flux."** EduTutor's three-hurdle model (Solve/Explain/**Transfer**) is *exactly* the shift assessment is making — from "did you produce output" to "can you demonstrate understanding under verification." And NCEA's 2027–2030 reform means the credential terrain is *genuinely confusing for parents right now* — peak demand for a "credential GPS." **The project is pointed at the right scarcity.**

**Tail-risk (must be named):**
1. If frontier labs ship persistent, curriculum-aware, parent-reporting "learning companions" (plausible within 24 months), they eat layers 2–4 of §0, not just the tutoring turn. Your moat compresses to pure local credential intelligence.
2. If the *value of credentials themselves* degrades (employers stop trusting NCEA/ATAR as AI muddies what a grade signals), the pathway layer's premise weakens. This is a 5–10 year horizon risk, not a Phase-A risk — but it's the existential one for the "doors-open" thesis.

**Net:** The macro trend is a tailwind *now* and for ~3–5 years. The same trend is the long-run threat. That asymmetry argues for **moving fast on the credential-intelligence moat while the window is open, and not over-investing in anything the labs will commoditise.**

---

## 6. What a Big-4 / VC due-diligence team would actually say

Putting on the PwC / Deloitte-EdTech-practice / pre-seed-VC hat, assessing this as an **infant (pre-seed, pre-revenue, founder-as-customer) project:**

**What they'd respect (the green flags):**
- Disciplined wedge (Scholarship-first = narrow, measurable, highest ACV).
- *Honest pessimism* baked into the product (feasibility check refuses over-optimistic plans). Rare and credible.
- "Architecture-for-scale while operating-at-two-students" — capital-efficient, correct sequencing.
- Correct strategic read that accountability > AI-novelty (Decision #1).
- The pathway/credential-versioning insight is genuinely differentiated domain IP.

**What they'd kill it on (the red flags):**
- **No efficacy evidence. n=2. Founder bias.** Uninvestable until there's third-party-credible outcome data.
- **Commodity core + hostile supplier** (vendor = competitor = platform risk).
- **TAM too small** for venture returns without unproven breadth expansion.
- **Content treadmill OpEx** with no demonstrated automation path.
- **Single-founder bus-factor**; build is "evenings and weekends."
- **No GTM proof, no willingness-to-pay evidence, no retention data.**
- **Regulated, high-liability surface** (minors + AI + academic stakes + NZ Privacy Act).

**Their verdict (paraphrased):**
> *"Thesis is interesting and the founder clearly understands the domain and the trap. But this is a science project, not a company — yet. It is **not fundable today** and should not try to raise. Continue it as a **self-funded validation experiment with a pre-committed kill-gate.** Do not build breadth. Do not productise. Spend every scarce hour buying ONE piece of externally-credible evidence: either (a) a measured outcome on ≥5–10 non-family students, or (b) demonstrable, verifiable superiority of the pathway/credential data asset. Come back when you have a number a stranger would believe."*

This is not a rejection. For a pre-seed infant project, "self-fund to one credible proof point, then talk" is the **standard and correct** verdict. Many strong companies sit exactly here.

---

## 7. Continue or drop? — The decision, with reasoning

### Verdict: **CONTINUE Phase A — but reframe what it proves, pre-commit a kill-gate, and re-weight where you spend hours.**

**Why continue (the real reasons — not optimism):**
1. **Downside is bounded and tiny.** Phase A is ~$70–150/month infra+API and your evenings. You are not risking capital; you're risking time you'd partly spend learning the domain anyway.
2. **It pays for itself even at n=2.** If it credibly offsets $500–1,000/month of tutoring for *your own* household, it has positive ROI before it is ever a "company."
3. **The pathway layer is a genuinely novel, defensible idea** that no chatbot and few EdTech players execute well. That option alone is worth keeping alive.
4. **You're building exactly where scarcity is migrating** (verified capability + credential navigation). The timing window is open *now*.

**Drop / pivot triggers (pre-commit these now, judge at the Week-16 gate):**
- ❌ **Retention fails:** the kids won't use it without nagging. (If the user won't show up, no measurement layer matters. This is the #1 kill signal.)
- ❌ **Marking trust fails:** you would not trust its grade on your own child's mock. (Trust is the whole product.)
- ❌ **No counterfactual signal:** held-out concepts improve just as fast as taught ones. (Then you're selling attention, not a system.)
- ⚠️ **Pathway layer turns out shallow:** if the doors-open layer is just a static requirements table a spreadsheet could do, the moat is illusory.

If two or more of these fire at Week 16 — **drop the product ambition** (keep it as a personal tool if you like, but stop pretending it's a startup).

---

## 8. Ongoing cost structure (realistic, NZ-context)

### Phase A (now → Week 16) — *current*
| Item | Monthly | Notes |
|---|---|---|
| LLM API (2 students, Sonnet-heavy) | ~$30–70 | Your own $0.40/session target × volume |
| Infra (Postgres/Redis/NATS local or cheap cloud) | ~$0–80 | Local Docker = ~$0; cheap cloud ~$50–80 |
| Langfuse / observability | $0 | Cloud free tier |
| **Founder time** | **10–15 hrs/wk** | The real cost. Opportunity cost is the line item that matters. |
| **Total cash** | **~$70–150/mo** | Negligible. |

### Phase B (productise, 5–50 students) — *conditional, only if gate passes*
| Item | One-off | Monthly @ ~50 students | Notes |
|---|---|---|---|
| Legal (NZ Privacy Act, minors, ToS, data residency) | $10–30k | — | Unavoidable before taking strangers' kids' data |
| LLM API COGS | — | ~$750–1,750 | $15–35/student/mo |
| Cloud (Azure AU-East, prod-grade) | — | $500–2,000 | |
| **Curriculum content maintenance** | — | **$3k–7k** *(or heavy founder time)* | **The structural cost driver.** Subject-expert validation per pack, per curriculum, refreshed yearly. This is what makes or breaks unit economics at scale. |
| Support / trust ops | — | founder, then $ | High-touch with anxious parents |
| **Burn (if hiring nobody)** | $10–30k | ~$4k–11k/mo | Plus your unpaid time |
| Typical NZ pre-seed raise (if you choose to) | $250k–750k | — | Only after a credible proof point |

**Unit economics sanity check:** $249/mo price vs $15–35/mo LLM COGS = ~85%+ *gross* margin on compute. **Healthy — but the content treadmill and trust/support are the costs that actually decide profitability, not compute.** Compute is the cheap part. People keep optimising the cheap part.

---

## 9. How far can it go? — three honest ceilings

1. **Personal tool (always achievable):** Replaces/augments your tutor spend. ROI-positive at n=2. Zero market risk. *This is the floor, and it's already a win.*
2. **NZ/AU lifestyle business ($200k–$2M ARR):** Scholarship wedge → NZ Y11–13 → AU Go8-aspirant families. Founder-led, revenue-funded, sustainable. **The most probable good outcome.** No VC needed, no VC-scale upside.
3. **Venture-scale ($50M+ ARR):** Requires one of: (a) automating curriculum-pack production so breadth stops being linear OpEx; (b) **unbundling the pathway layer into a standalone, broad, high-margin "credential GPS"** that doesn't depend on the tutoring engine at all (see below); (c) a B2B2C school/MoE channel. **Unproven, but (b) is the most interesting unexplored option in the whole plan.**

### The under-explored bet: ship the pathway layer *without* the tutor
The doors-open / credential-intelligence layer might be a **bigger, more defensible, lower-COGS business than the tutor** — a "credential GPS" for NZ+AU parents navigating NCEA reform, ATAR conversion, and university entry. It has near-zero LLM COGS, a real data moat, latent-but-monetisable demand, and *no dependency on the commoditising tutoring layer*. Worth a deliberate Phase-B spike to test demand for it **standalone.** It may be the actual company hiding inside the project.

---

## 10. Concrete "how to continue" — next 6 actions

1. **Add a counterfactual to Phase A eval.** Hold out ≥1 concept cluster; compare trajectory. Cheap, transforms credibility of your own go/no-go.
2. **Make marking reliability a hard gate.** Build a human-graded gold set (you mark 50 exemplar answers); require ≥95% band-agreement, not 80%, before trusting marking in front of anyone.
3. **Pre-write the kill criteria** (§7) into `00_PROJECT_OVERVIEW.md` now, so the Week-16 decision is honest and not motivated reasoning.
4. **Re-weight your hours:** *stop polishing the tutoring turn.* Ride the model's curve. Pour scarce time into the two things labs won't build — **credential-pathway data and trustworthy mastery measurement.**
5. **Spike the standalone pathway product** (§9) as a 1-week Phase-B experiment: would a NZ parent pay for the doors-open dashboard *alone*, no tutor? Test demand before building breadth.
6. **Get one non-family data point** before any productisation spend: 3–5 borrowed students (friends' kids), measured. That single number is what turns "science project" into "fundable."

---

## 11. One-paragraph bottom line

The tutoring layer is a commodity and you are right to fear being a wrapper there — so **don't compete there; ride it.** The real, defensible value is the **accountability layer (visibility for the anxious parent) and the pathway/credential-intelligence layer (a genuine data moat nobody else maintains well for NZ+AU).** As a startup this is *not venture-fundable today* (n=2, founder's own kids, commodity core, hostile supplier, tiny home market, content-treadmill OpEx) — a Big-4/VC team would say "self-fund to one credible proof point, don't raise, don't build breadth." But the downside is near-zero, it's ROI-positive even as a personal tool, and it's aimed squarely at where value is migrating in an AI world (verified capability + credential navigation). **Continue Phase A; reframe it around a real counterfactual and a hard marking gate; pre-commit kill criteria; stop polishing the tutor; and seriously test whether the pathway layer is a bigger business on its own.**

---

## § 中文版 — 决策摘要

### 核心问题（决定一切的那一个）
> "如果学生直接打开 Claude/GPT 聊天就能学，那这套系统的价值在哪？"

**残酷但正确的答案：辅导对话本身是大宗商品（commodity），永远不会是护城河。** 前沿模型厂商正主动进入辅导场景（ChatGPT 学习模式、Gemini Guided Learning、Khanmigo）。任何"活在对话里"的价值都会被模型供应商复制——而供应商同时是你的上游和竞争对手。**你担心"沦为套壳（wrapper）"——在辅导层这个担心完全正确；但在路径层这个担心是多余的。**

真正不可替代、聊天机器人结构上做不到的，是这四层里的后三层：
- 辅导对话 → **大宗商品，别在这里竞争，搭便车。**
- 纵向掌握度模型（事件溯源、衰减、间隔重测、多界面验证）→ **留存抓手。**
- 对照真实 NZQA/CIE 评分标准的批改 → **信任抓手。**
- 多年升学路径 / 门户追踪（NZ+AU Go8、ATAR 换算表、NCEA 改革版本管理）→ **唯一真正的护城河。**

**最锋利的价值定位（value position）：**
> **EduTutor 不是一个辅导老师，而是架在大宗商品化 AI 辅导之上的"问责 + 升学路径"层。不要卖辅导，要卖"证据"和"路径"。**

### 大顾问公司（PwC / Deloitte / VC）会怎么看这个"婴儿期项目"
- **会欣赏：** 切入点纪律（Scholarship 优先）、产品里内建的"诚实悲观"（不接受过度乐观的计划）、小规模运营但架构面向规模、问责优先于 AI 噱头的判断、升学路径这个真正差异化的领域 IP。
- **会否决：** 没有疗效证据、样本只有 2 个且是创始人自己的孩子、核心是大宗商品、供应商即竞争对手（平台风险）、本土市场太小、内容维护是持续高成本、单人团队风险、没有 GTM/付费/留存证据、面向未成年人的高合规高责任风险。
- **结论（标准且正确）：** "这是一个科学实验，还不是一家公司。**现在不可融资，也不该去融。** 用自有资金当作验证实验继续做，预设好'砍掉'的判定线。不要扩品类、不要急着产品化。把每一个稀缺工时用来换取**一个外部可信的证据点**：要么 5–10 个非家庭学生的可测量成果，要么证明升学路径数据资产确实更优。拿到一个陌生人会相信的数字再回来。"

### 继续还是放弃？
**判定：继续 Phase A——但要重构它要证明什么、预设砍掉条件、并重新分配你的工时。**

- **为什么继续（真实理由，不是乐观）：**
  1. 下行风险极小：每月约 $70–150 + 你的晚上时间，不烧资本。
  2. 即使只服务 2 个孩子也回本：抵消你自家 $500–1,000/月的辅导支出，ROI 为正。
  3. 升学路径层是真正新颖、可防御的点子。
  4. 你正好瞄准了 AI 时代价值迁移的方向（被验证的真实能力 + 学历体系导航），且时间窗口现在打开。

- **砍掉 / 转向的触发条件（现在就写死，第 16 周判定）：**
  - ❌ 留存失败：不催就不用 → **第一杀手信号。**
  - ❌ 批改信任失败：你不敢相信它给自己孩子模拟卷的打分。
  - ❌ 没有反事实信号：不教的概念和教的概念进步一样快 → 你卖的是"关注"而非"系统"。
  - ⚠️ 路径层很浅：如果只是一张电子表格就能做的静态要求表，护城河是幻觉。
  - 若第 16 周有两条以上成立 → **放弃产品野心**（可留作私人工具，但别再当创业项目）。

### 持续成本（现实，新西兰语境）
- **Phase A（现在）：** 每月约 $70–150 现金 + 每周 10–15 小时（**真正的成本是你的时间/机会成本**）。
- **Phase B（产品化，5–50 个学生，仅在通过判定后）：** 法务一次性 $10–30k；LLM 成本约 $750–1,750/月；云 $500–2,000/月；**课程内容维护 $3k–7k/月——这才是决定规模化单位经济的结构性成本驱动，不是算力。** 算力毛利 ~85%，但内容维护和信任/支持才决定真正能否盈利。

### 能走多远——三个诚实的天花板
1. **私人工具（必然可达）：** 替代辅导支出，n=2 即 ROI 为正。**这是底线，已经算赢。**
2. **NZ/AU 现金流型生意（$200k–$2M ARR）：** Scholarship 切入 → NZ Y11–13 → 向往 AU Go8 的家庭。创始人主导、靠收入自养。**最可能的好结局，但没有 VC 级别的上行空间。**
3. **风投级别（$50M+ ARR）：** 需要满足其一：(a) 用自动化把"课程包生产"成本从线性降下来；(b) **把升学路径层拆出来做成独立、宽覆盖、高毛利的"学历导航 GPS"**，不依赖辅导引擎；(c) B2B2C 学校/教育部渠道。**(b) 是整个计划里最值得探索却被忽视的选项——它可能才是藏在项目里的那家真公司。**

### 怎么继续——接下来 6 个动作
1. **给 Phase A 评估加"反事实"：** 留出至少 1 个不教的概念簇做对照。便宜，但极大提升可信度。
2. **把批改可靠性设为硬性闸门：** 自建人工评分黄金集，要求 ≥95% 等级一致（不是 80%）才敢在任何人面前用。
3. **现在就把"砍掉条件"写进 `00_PROJECT_OVERVIEW.md`**，让第 16 周的决定诚实、不自欺。
4. **重新分配工时：别再打磨辅导对话**，搭模型进步的便车。把稀缺时间投到厂商不会做的两件事——**学历路径数据 + 可信的掌握度测量。**
5. **做一个独立路径产品的探针**（1 周实验）：NZ 家长会不会单独为"门户仪表盘"付费、不要辅导功能？先测需求再扩品类。
6. **在任何产品化花费前拿到一个非家庭数据点：** 3–5 个借来的孩子（朋友的孩子），可测量。**这一个数字，能把"科学实验"变成"可融资项目"。**

### 一句话结论
辅导层是大宗商品，你怕在那里沦为套壳是对的——**所以别在那竞争，搭便车就好。** 真正可防御的价值是**问责层（给焦虑家长的可见性）**和**升学路径/学历情报层（NZ+AU 没人维护得好的真实数据护城河）。** 作为创业项目，今天它**不具备风投融资条件**（样本 2、自家孩子、核心是大宗商品、供应商即对手、本土市场小、内容维护是持续成本）——大顾问/VC 会说"自筹资金跑到一个可信证据点，别融资、别扩品类"。但它下行风险近乎为零、即便当私人工具也 ROI 为正、且正好瞄准 AI 时代价值迁移的方向。**继续 Phase A；围绕真实反事实和硬性批改闸门重构它；预设砍掉条件；停止打磨辅导；并认真验证升学路径层能否独立成为更大的生意。**
