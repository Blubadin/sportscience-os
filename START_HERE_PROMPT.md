# START_HERE_PROMPT.md — Sprint Execution Guide

## Workflow (GitHub Sprint-by-Sprint via PRs)

Work sequentially from Sprint 0 through Sprint 4 (including Sprint 2.5). Between sprints, open a PR linked to the Sprint Issue, ensure GitHub Actions CI is green, merge to `main`, and start a fresh agent context so specs and code stay accurate.

## Option A: Step-by-Step Sprint Prompts (Recommended)

- **Sprint 0:** `Read CLAUDE.md, docs/01_PRODUCT_AND_NUTRITION_SPEC.md, and docs/02_DATABASE_AND_API_SPEC.md, then execute docs/sprints/SPRINT_0_FOUNDATION.md completely and verify all tests pass.`
- **Sprint 1:** `Read CLAUDE.md and docs/01_PRODUCT_AND_NUTRITION_SPEC.md, then execute docs/sprints/SPRINT_1_IAM_DASHBOARD.md completely and verify all tests pass.`
- **Sprint 2:** `Read CLAUDE.md and docs/01_PRODUCT_AND_NUTRITION_SPEC.md, then execute docs/sprints/SPRINT_2_NUTRITION_LOOP.md completely and verify all tests pass.`
- **Sprint 2.5:** `Read CLAUDE.md and docs/03_AI_PIPELINE_AND_GAMIFICATION_SPEC.md, then execute docs/sprints/SPRINT_2_5_FUELING_FLAME.md completely and verify all tests pass.`
- **Sprint 3:** `Read CLAUDE.md, docs/01_PRODUCT_AND_NUTRITION_SPEC.md, and docs/03_AI_PIPELINE_AND_GAMIFICATION_SPEC.md, then execute docs/sprints/SPRINT_3_AI_MEAL_PLAN.md completely and verify all tests pass.`
- **Sprint 4:** `Read CLAUDE.md and docs/02_DATABASE_AND_API_SPEC.md, then execute docs/sprints/SPRINT_4_SPORTS_SCIENCE_SCOUT.md completely and verify the full regression suite passes.`

## Option B: Sequential End-to-End Prompt

```text
Read `CLAUDE.md` and all specification files in `docs/` (`01_PRODUCT_AND_NUTRITION_SPEC.md`, `02_DATABASE_AND_API_SPEC.md`, `03_AI_PIPELINE_AND_GAMIFICATION_SPEC.md`).

Build **SPORTSCIENCE OS** end-to-end by executing each sprint plan in `docs/sprints/` strictly in sequential order:
1. `docs/sprints/SPRINT_0_FOUNDATION.md`
2. `docs/sprints/SPRINT_1_IAM_DASHBOARD.md`
3. `docs/sprints/SPRINT_2_NUTRITION_LOOP.md`
4. `docs/sprints/SPRINT_2_5_FUELING_FLAME.md`
5. `docs/sprints/SPRINT_3_AI_MEAL_PLAN.md`
6. `docs/sprints/SPRINT_4_SPORTS_SCIENCE_SCOUT.md`

Execution Rules:
- Do NOT skip any sprint or leave TODO stubs in core domain logic, RBAC guards, or database migrations.
- At the end of EACH sprint, run ALL verification criteria listed in that sprint file (`alembic upgrade head`, idempotent seed, `pytest`, `npx tsc --noEmit`, `npm run build`).
- After Sprint 4 passes all regression tests and builds cleanly, output a concise final report summarizing architecture, test counts, and startup instructions.
```
