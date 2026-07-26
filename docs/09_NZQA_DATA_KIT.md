# NZQA Data Kit — turning the demo into a *validated* product

The marking engine runs today, but on **placeholder** gradings. To get a real
go/no-go signal you replace the placeholder pack with **authoritative NZQA** content.
This is a ~20–30 minute manual job (downloads + copy-paste). I can't automate it —
NZQA blocks automated downloads (HTTP 403) and the gradings are Crown copyright, so
**inventing them would poison the one validation signal that matters.**

---

## Important: which standard you actually want

The **2024 NCEA reform expired the old standalone Level 1 Physics** (incl. the wave
standard **AS90938** "Demonstrate understanding of aspects of wave behaviour").
Waves now sit inside the new **Level 1 Science** matrix (AS91920–91924), live
2024–2027. *This is exactly the credential-schema-versioning problem in
`docs/00_PROJECT_OVERVIEW.md`.*

For **validating the marking mechanism**, you have two good options:

| Option | Source | Why |
|---|---|---|
| **A — Old AS90938 (recommended for validation)** | 2012–2019 papers + assessment schedules | Pure wave-behaviour questions with clean, published N/A/M/E schedules. Best signal-to-noise for testing "can the engine grade like NZQA". |
| **B — New Science AS9192x (recommended for product)** | 2024+ papers + schedules | Matches what your Y9 student will actually sit. Waves are mixed into broader Science, so noisier to isolate. |

Start with **A** to validate, then move to **B** for the real product. The pack
format is identical; only the content differs.

---

## What to download (manual — open these in a browser on your machine)

NZQA Physics past exams & schedules (Option A):
- https://www2.nzqa.govt.nz/ncea/subjects/past-exams-and-exemplars/physics/

For each year (do 3 years, e.g. 2017–2019), grab the **wave behaviour** standard:
1. **Exam paper** (the questions) — PDF
2. **Assessment schedule** (the official N/A/M/E judgements per question) — PDF
3. **Exemplars / student exemplars** (real answers at each grade) — PDF if available

NZQA Science (Option B):
- https://www2.nzqa.govt.nz/ncea/subjects/past-exams-and-exemplars/science/
- Standard page: https://www.nzqa.govt.nz/ncea/assessment/view-detailed.do?standardNumber=91923

> If you have a school/teacher login (MyNZQA / learner portal), download the
> **unredacted** versions — public ones are sometimes redacted for copyright.

---

## Where the data goes (4 files)

Edit these files under `packages/curriculum-packs/ncea_l1_physics_waves/`:

| File | What to put in it |
|---|---|
| `pack.yaml` | The standard's **band descriptors** — paste the holistic N/A/M/E wording from the standard / schedule. Set `source:` to the real standard number. |
| `rubric.yaml` | One entry per markable **criterion** from the assessment schedule, with what Achieved / Merit / Excellence look like. |
| `exemplars.yaml` | 1–2 **real exemplar answers per band** (from NZQA exemplars), labelled with the band NZQA gave them. These calibrate the grader. |
| `gold_set.yaml` | **~30 real student answers** with the **band NZQA's schedule assigns**. Set `source: verified` on each. Include the nasty **A/M** and **M/E** borderline cases — that's where LLM markers fail. |

Each file already contains placeholder examples in the right shape — just replace the
content. The `# SOURCE STATUS: PLACEHOLDER` banner at the top of each is your
checklist; delete it once the file holds verified data.

---

## Then run the validation

```bash
cd apps/api
# offline mechanism check (no key) — proves the pipeline + metric work:
uv run pytest -q

# real reliability run — needs ANTHROPIC_API_KEY or AZURE_FOUNDRY_API_KEY for live grading:
ANTHROPIC_API_KEY=sk-ant-... uv run python -m edututor_api.services.marking_eval ncea_l1_physics_waves
```

You'll get a report with **exact agreement**, **adjacent agreement**,
**quadratic weighted kappa**, a confusion matrix, and a **trust gate**
(exact ≥ 85% AND κ ≥ 0.80).

- **PASS** → the engine grades like NZQA. Green light to keep building.
- **FAIL** → the cheapest possible kill-signal. You learned it in an afternoon, not
  after building a company on it.

> Until at least one `gold_set.yaml` item is `source: verified`, every run prints a
> warning that the numbers validate the *mechanism only*, not real accuracy.

---

## What I can do once you've pasted the data in

Tell me the standard number and paste the schedule text (or commit the filled YAMLs),
and I'll: structure it into the pack format, spawn the `curriculum-validator`
subagent to check it against the source, run `marking_eval`, and report the trust
numbers back to you.
