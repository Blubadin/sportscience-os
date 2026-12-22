# Sprint 1: IAM, RBAC Privacy Wall, PDPA Consent, Dietitian Dashboard & 7-Tab Athlete Profile

Read `CLAUDE.md` and `docs/01_PRODUCT_AND_NUTRITION_SPEC.md` first.

## 1. Files to Create / Update

- **Backend (`apps/api/`):**
  - `app/core/security.py` (JWT access + refresh tokens, bcrypt hashing)
  - `app/core/rbac.py` (`get_current_user`, `require_roles`, `verify_athlete_access(athlete_id, scope)`)
  - `app/core/audit.py` (Immutable `audit_logs` writer)
  - `app/modules/iam/{router,service,schemas}.py`:
    - `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `GET /api/v1/auth/me`
    - `POST /api/v1/iam/invite`
    - `GET/POST /api/v1/athletes/{athlete_id}/consents` (versioned PDPA consent + revocation)
  - `app/modules/athletes/{router,service,schemas}.py`:
    - `GET/POST /api/v1/athletes`
    - `GET /api/v1/athletes/{athlete_id}/profile` (role-filtered payload + `allowed_tabs`)
    - `PATCH /api/v1/athletes/{athlete_id}/display-mode`
    - `GET/POST /api/v1/athletes/{athlete_id}/anthropometry`
  - `app/modules/dashboard/{router,service,schemas}.py`:
    - `GET /api/v1/dashboard/dietitian/overview` (4 KPI metrics, team compliance trend, prioritized Attention Queue, Athlete Monitoring list)
  - `tests/test_rbac.py` & `tests/test_athletes_api.py`
- **Frontend (`apps/web/`):**
  - `src/lib/{api-client,auth-store}.ts`
  - `src/app/(auth)/login/page.tsx` & `src/app/(auth)/consent/page.tsx` (Thai PDPA consent UI)
  - `src/app/(dashboard)/layout.tsx` (Navy `#101C2B` 9-item sidebar + topbar with search/notifications/user menu)
  - `src/app/(dashboard)/overview/page.tsx` (Dietitian Dashboard)
  - `src/app/(dashboard)/athletes/page.tsx` (Directory + Add Athlete drawer)
  - `src/app/(dashboard)/athletes/[id]/page.tsx` (Unified 7-Tab Athlete Profile respecting `allowed_tabs`)
  - `src/components/ui/{StatusBadge,KpiCard,EmptyModuleState}.tsx`

## 2. Verification Criteria (Must Pass 100%)

1. `pytest tests/test_rbac.py tests/test_athletes_api.py` passes:
   - Login + JWT for all 5 roles.
   - `SC_COACH` receives `403 Forbidden` on `detailed_food_logs`.
   - `SC_COACH` allowed `nutrition_summary` ONLY after active PDPA consent, and blocked again upon revocation.
   - Org B user receives `403`/`404` for Org A athletes.
   - Creating an athlete writes to `audit_logs`.
2. `npx tsc --noEmit` and `npm run build` in `apps/web` pass with zero errors.
