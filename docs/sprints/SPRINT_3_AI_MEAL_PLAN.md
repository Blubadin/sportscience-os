# Sprint 3: Sports Nutrition Calc Engine, 2-Stage AI Food Recognition, Meal Plan Builder & AI Weekly Summary

Read `CLAUDE.md`, `docs/01_PRODUCT_AND_NUTRITION_SPEC.md`, and `docs/03_AI_PIPELINE_AND_GAMIFICATION_SPEC.md` first.

## 1. Files to Create / Update

- **Backend (`apps/api/`):**
  - `app/modules/nutrition/calc_engine.py`:
    - `calculate_rmr` (Cunningham when `ffm_kg` present, else Mifflin-St Jeor)
    - `calculate_energy_availability` (`OPTIMAL >= 45`, `CAUTION 30–44.9`, `LEA_RED_S_RISK < 30`)
    - `get_periodized_macro_targets` (`REST`, `LIGHT`, `MODERATE`, `HEAVY`, `COMPETITION`, `CARB_LOAD`, `TRAVEL`)
    - `calculate_protein_pacing` (per-meal `0.3–0.4 g/kg` distribution)
    - `calculate_sweat_rate` (`sweat_rate_l_hr`, `dehydration_pct`, `rehydration_target_ml`)
    - `rescale_meal_plan_items` (scales grams by `target_weight / source_weight` and snaps Thai units cleanly to `0.5`)
  - `app/modules/nutrition/{plan_router,plan_service}.py`:
    - `POST /api/v1/nutrition-plans`
    - `PUT /api/v1/nutrition-plans/{plan_id}` (immutable new version + `adjustment_reason` + `audit_logs`)
    - `POST /api/v1/nutrition-plans/{plan_id}/copy` (supports `auto_scale_by_weight: bool`)
    - `GET /api/v1/athletes/{athlete_id}/plans/active` & `/history`
  - `app/modules/ai_intelligence/`:
    - `vlm_adapter.py` (**Gemini primary**, OpenAI optional, and deterministic `MockVLMAdapter` when `AI_PROVIDER=mock`)
    - `food_recognition.py` (2-stage hybrid pipeline via FastAPI `BackgroundTasks`: VLM decomposition + max 2 clarification Qs -> deterministic `food_items` lookup; NEVER sets `is_clinically_verified = true`)
    - `weekly_summary.py` (`POST /api/v1/ai/athletes/{athlete_id}/weekly-summary` with explicit citations, verified vs. unverified counts, and *Suggested Review*)
  - `tests/test_nutrition_calc.py` & `tests/test_ai_pipeline.py`
- **Frontend (`apps/web/`):**
  - `src/app/(dashboard)/nutrition/plans/builder/page.tsx` (Meal Plan Builder + sticky Live Target Bar + Protein Pacing chart + Copy Plan Auto-Rescale modal + Version History drawer)
  - `src/app/(athlete)/plan/page.tsx` (Active plan grouped by meal timing slot, respecting `nutrition_display_mode`)
  - `src/components/athlete/ClarificationStep.tsx` (1–2 quick-tap buttons inside `FastFoodLogger`)
  - `src/components/nutrition/WeeklyAISummaryCard.tsx` (with verified/unverified amber badges)

## 2. Verification Criteria (Must Pass 100%)

1. `pytest tests/test_nutrition_calc.py` passes exact math:
   - Cunningham RMR (`ffm_kg=58.4`) == `1784.8`.
   - EA (`2000 kcal`, `500 EEE`, `58 kg FFM`) == `25.86` -> `LEA_RED_S_RISK`.
   - Copy Plan rescale `70kg -> 84kg` scales portions by `1.20x`.
   - Editing active plan creates v2, archives v1, logs to `audit_logs`.
2. `pytest tests/test_ai_pipeline.py` passes:
   - 2-stage lookup calculates macros deterministically from `food_items`.
   - `is_clinically_verified` stays `false` after AI processing.
   - Clarification Q&A updates `athlete_confirmed_items` macros accurately.
   - Weekly summary cites records and never modifies plans.
3. `npx tsc --noEmit` and `npm run build` in `apps/web` pass with zero errors.
