# Sprint 4: Cross-Module Sports Science & Sports Scout v2 Integration

Read `CLAUDE.md` and `docs/02_DATABASE_AND_API_SPEC.md` first.

## 1. Files to Create / Update

- **Backend (`apps/api/`):**
  - `app/modules/sports_science/`:
    - `training_router.py` (`GET/POST /api/v1/athletes/{athlete_id}/training-sessions`, sRPE, 7-day acute, 28-day chronic, ACWR, `estimated_eee_kcal`)
    - `performance_router.py` (`GET/POST /api/v1/athletes/{athlete_id}/performance-tests`)
    - `recovery_router.py` (`GET/POST /api/v1/athletes/{athlete_id}/recovery-logs` hooked into gamification `RECOVERY_CHECKIN` + `gi_distress_flag`)
    - `cross_module_service.py` (Multi-dimensional 7/14/28-day view combining Nutrition EA/Intake + Training sRPE/EEE + Recovery/GI + Performance without collapsing into a single opaque score)
  - `app/modules/integrations/`:
    - `api_keys.py` (Org-scoped API key generation, SHA-256 hash, `X-API-Key` guard)
    - `sports_scout_router.py`:
      - `POST /api/v1/integrations/sports-scout/sessions` (Idempotent upsert on `(organization_id, 'SPORTS_SCOUT_V2', external_session_id)` + automatic EA recalculation + Amber/Red Dietitian Attention Queue alert & WebSocket push when `estimated_eee_kcal` spikes `>300 kcal` above plan or `EA < 30`)
  - `tests/test_sports_science_modules.py` & `tests/test_sports_scout_integration.py`
- **Frontend (`apps/web/`):**
  - `src/components/athletes/OverviewCrossModule.tsx` (4 aligned cards + dual-axis CHO/Kcal vs. sRPE/EEE chart + EA band + Recovery/GI flags)
  - Populate live UI for Athlete Profile tabs: `Training`, `Performance`, `Recovery`, `Video` (linking to `video_analysis_url`).
  - `src/app/(dashboard)/{training,performance,recovery}/page.tsx`
  - `src/app/(dashboard)/settings/integrations/page.tsx` (API Key manager + "Test Sports Scout v2 Webhook" button + logs)
  - Add 30-second Daily Recovery Check-in card to `/m/home`.
- Update root `README.md` with complete local startup instructions & synthetic seeded dev credentials for all 5 roles.

## 2. Verification Criteria (Must Pass 100%)

1. Full regression suite `pytest` (Sprint 0 through Sprint 4) passes 100%:
   - Training sRPE & ACWR calculations accurate.
   - Sports Scout v2 webhook validates `X-API-Key` (`401` on invalid), maps `athlete_code`, is idempotent on duplicate `external_session_id`, recalculates EA, and pushes Attention Queue alert on high-EEE match (`640 kcal`).
   - All Sprint 1 RBAC Privacy Wall tests and Sprint 2.5 Streak tests pass with zero regressions.
2. `npx tsc --noEmit` and `npm run build` in `apps/web` pass with zero errors.
