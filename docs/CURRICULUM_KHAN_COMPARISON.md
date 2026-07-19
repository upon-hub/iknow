# iKnow Curriculum vs Khan Academy — Gap Analysis

**Date:** 2026-07-19  
**Scope:** Phase A pilot (Y11 NCEA L1, Y9 foundation). Compare existing iKnow curriculum packs to the Khan Academy high-school math and science catalog.

---

## 1. What iKnow has today

| Pack | Subject | Level | Topics covered | Khan equivalent |
|---|---|---|---|---|
| `ncea_l1_physics_waves` | Physics | NCEA L1 | Wave equation, refraction, reflection, diffraction, superposition | KA Physics → Waves and sound (~30%); Light and optics (~20%) |
| `cambridge_igcse_physics_motion` | Physics | IGCSE | Average speed, F=ma, motion graphs | KA Physics → One-dimensional motion (~60%); Forces and Newton's laws (~30%) |
| `cambridge_a_level_physics_mechanics` | Physics | A-Level | Newton's laws, kinematics, momentum, work-energy, projectiles | KA Physics → Forces; Work and energy; Momentum; Gravitation (~70% of mechanics) |
| `ib_physics_measurements` | Physics | IB SL | SI units, uncertainty, error, vectors/scalars | KA Physics → No dedicated unit; measurement is scattered in intro labs (~small) |
| `ncea_l1_math_linear` | Math | NCEA L1 | Linear equations, gradients, graph interpretation | KA Algebra 1 → Linear equations and functions (~25%) |
| `ib_myp_mathematics_linear` | Math | MYP | Same linear-relationship subset | KA Algebra 1 → Linear equations and functions (~25%) |

**Verdict:** iKnow's packs are deliberately narrow "marking/mechanism spikes" built to validate the engine, not full courses. They are **not yet at Khan Academy course breadth**.

---

## 2. Khan Academy courses iKnow should match or exceed

### Math

| Khan course | Key units | iKnow coverage | Gap priority |
|---|---|---|---|
| Pre-algebra / Arithmetic | Negative numbers, fractions, decimals, ratios, percentages, basic expressions | **None** | High (Y9 foundation) |
| Algebra 1 | Linear equations/inequalities, systems, exponents/radicals, polynomials, factoring, quadratics, functions | Linear only (~25%) | High |
| Geometry | Transformations, congruence/similarity, right triangles/trig, analytic geometry, circles, area/volume | **None** | Medium-High |
| Algebra 2 | Complex numbers, polynomials, rational expressions, exponentials/logarithms, trigonometry, modeling | **None** | High (Y11 extension) |
| Precalculus | Vectors, matrices, polar/parametric, conics, sequences/series, limits | **None** | Medium |
| Calculus | Limits, derivatives, integrals, differential equations, applications | **None** | Medium (Scholarship track) |
| Statistics & Probability | Summarizing data, distributions, regression, inference | **None** | Medium |

### Physics

| Khan topic / course | Key units | iKnow coverage | Gap priority |
|---|---|---|---|
| One-dimensional motion | Kinematics, graphs, acceleration, free fall | Partial (`cambridge_igcse_physics_motion`) | High |
| Two-dimensional motion | Projectiles, vectors, relative motion | Partial (`cambridge_a_level_physics_mechanics`) | Medium |
| Forces and Newton's laws | Newton's laws, friction, tension, equilibrium, circular motion | Partial (both motion + mechanics packs) | High |
| Work and energy | Work, kinetic/potential energy, conservation, power | Partial (`cambridge_a_level_physics_mechanics`) | High |
| Momentum and collisions | Impulse, conservation of momentum, elastic/inelastic | Partial (`cambridge_a_level_physics_mechanics`) | High |
| Gravitation and circular motion | Universal gravitation, orbits, centripetal force | Partial (`cambridge_a_level_physics_mechanics`) | Medium |
| Waves and sound | Wave properties, sound, Doppler, standing waves | Partial (`ncea_l1_physics_waves`) | Medium |
| Light and optics | Reflection, refraction, lenses, mirrors, interference | Partial (`ncea_l1_physics_waves`) | Medium |
| Electricity and magnetism | Charge, electric field, circuits, magnetic field, induction | **None** | High |
| Thermodynamics | Temperature, heat, laws of thermodynamics, entropy | **None** | Medium |
| Modern physics | Quantum, atoms, nuclei, radioactivity | **None** | Medium (Scholarship) |

### Other sciences (KA has strong coverage; iKnow has none)

| Subject | KA course scope | iKnow coverage | Priority for pilot |
|---|---|---|---|
| Biology | Cells, genetics, evolution, ecology, human body | None | Medium (Y9 science) |
| Chemistry | Atoms, periodic table, bonding, stoichiometry, acids/bases, redox | None | Medium-High (Y11) |

---

## 3. Recommended pack roadmap (Phase A → Phase B)

### Phase A — fill pilot gaps first (now → Term 4 2026)

1. **`ncea_l1_math_algebra1`** — full Algebra 1 aligned to NCEA L1 Math standards (linear, quadratics, exponents, systems, basic functions). Replaces the narrow `ncea_l1_math_linear` pack.
2. **`ncea_l1_physics_full`** — broaden waves pack into a full NCEA L1 Physics standard covering mechanics, energy, electricity, and waves.
3. **`cambridge_igcse_math_core`** — Pre-algebra / Algebra 1 core for the Y9 foundation student, bridging to NCEA/NZCE.
4. **`cambridge_igcse_physics_full`** — complete IGCSE Physics coverage (motion, forces, energy, waves, E&M) to match Khan breadth.

### Phase B — scholarship / breadth

5. `ncea_l2_math_algebra2` (Algebra 2 / Precalc)
6. `ncea_l2_physics_full`
7. `cambridge_igcse_chemistry`
8. `cambridge_igcse_biology`
9. `scholarship_calculus` and `scholarship_physics`

---

## 4. Quality guardrails

- All new packs must start as `source: PLACEHOLDER` and be verified against the official standard (NZQA, Cambridge, IBO) before being marked `verified`.
- Keep the existing narrow spike packs for engine regression tests; do **not** delete them.
- Each pack needs at minimum: `pack.yaml` (band descriptors + criteria), `questions.yaml` (anchor/standard/transfer), `exemplars.yaml`, `rubric.yaml`, `gold_set.yaml`.
- Do not author questions from memory for high-stakes credentials — use the `curriculum-validator` subagent or source documents.

---

## 5. Concrete next actions

1. **Deprecate / merge** `ncea_l1_math_linear` and `ib_myp_mathematics_linear` into a single broader `ncea_l1_math_algebra1` pack.
2. **Expand** `ncea_l1_physics_waves` into `ncea_l1_physics_full` by adding mechanics and electricity criteria (or create a separate pack and link them as a course group).
3. **Create skeletons** for `cambridge_igcse_math_core` and `cambridge_igcse_physics_full` so the Y9 student has a complete learning path.
4. **Add a curriculum index** (`packages/curriculum-packs/index.yaml`) that maps packs to credential schemas, subjects, and grade levels, so the UI can show "courses" instead of isolated packs.
