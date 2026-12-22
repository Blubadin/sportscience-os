# Sprint 2: Nutrition Core Loop (Athlete Mobile PWA + Dietitian Split-View Review + Real-Time Chat)

Read `CLAUDE.md` and `docs/01_PRODUCT_AND_NUTRITION_SPEC.md` first.

## 1. Files to Create / Update

- **Backend (`apps/api/`):**
  - `app/core/storage.py` (Async S3/MinIO image uploader + presigned URLs, MIME/10MB validation)
  - `app/modules/nutrition/state_machine.py` (Strict FoodLog transitions, `409 Conflict` on invalid transitions)
  - `app/modules/nutrition/{router,service,schemas}.py`:
    - `GET /api/v1/foods/search?q=&source=&limit=20` (`pg_trgm` fuzzy Thai + English search)
    - `POST /api/v1/foods/custom`
    - `POST /api/v1/athletes/{athlete_id}/food-logs`
    - `PATCH /api/v1/food-logs/{log_id}/confirm`
    - `GET /api/v1/nutrition/review-queue`
    - `POST /api/v1/food-logs/{log_id}/verify` (Writes `verified_items`, recalculates macros deterministically from `food_items`, flips `is_clinically_verified = true`, creates linked feedback message, logs audit)
    - `POST /api/v1/food-logs/{log_id}/acknowledge`
    - `GET/POST /api/v1/athletes/{athlete_id}/hydration-logs` (auto sweat rate & dehydration % calc)
  - `app/modules/communication/{ws_manager,router,service,schemas}.py` (using Redis Pub/Sub):
    - `WS /api/v1/ws/organizations/{org_id}/events`
    - `GET/POST /api/v1/athletes/{athlete_id}/messages` (supports `linked_entity_type="FOOD_LOG"`)
  - `tests/test_food_log_workflow.py` & `tests/test_hydration_and_chat.py`
- **Frontend (`apps/web/`):**
  - `src/app/(athlete)/layout.tsx` (Mobile-First PWA shell: 5-tab Bottom Nav `Home | Diary | Plan | Messages | Profile` + prominent Teal `#1C9D91` FAB)
  - `src/app/(athlete)/{home,diary,messages,profile}/page.tsx` (strictly respecting `nutrition_display_mode`)
  - `src/components/athlete/FastFoodLogger.tsx` (4 entry modes: Photo, Text, Voice `th-TH`, DB Search + Thai household units + Confirm Before Saving screen)
  - `src/app/(dashboard)/nutrition/page.tsx` & `src/app/(dashboard)/nutrition/review/page.tsx` (3-Pane Split-View Food Diary Review)
  - `src/app/(dashboard)/messages/page.tsx`

## 2. Verification Criteria (Must Pass 100%)

1. `pytest tests/test_food_log_workflow.py tests/test_hydration_and_chat.py` passes:
   - Full loop: create -> confirm -> verify (with edited portions) -> linked message -> acknowledge.
   - Invalid state jump returns `409`.
   - `ai_raw_output` and `athlete_confirmed_items` remain untouched after Dietitian verification.
   - Hydration flags dehydration `> 2%`.
   - `GET /api/v1/foods/search?q=กะเพรา` returns seeded Thai food with `household_servings`.
2. `npx tsc --noEmit` and `npm run build` in `apps/web` pass with zero errors.
