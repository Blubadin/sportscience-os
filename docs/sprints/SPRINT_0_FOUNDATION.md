# Sprint 0: Monorepo Foundation, Docker, Database Schema & Thai Food Seed

Read `CLAUDE.md`, `docs/01_PRODUCT_AND_NUTRITION_SPEC.md`, and `docs/02_DATABASE_AND_API_SPEC.md` first.

## 1. Files & Structure to Create

- **Root:**
  - `docker-compose.yml` (PostgreSQL 16 with `pg_trgm`, Redis 7, MinIO S3-compatible storage with auto-created `sportscience-media` bucket)
  - `.env.example`
- **Backend (`apps/api/`):**
  - `pyproject.toml` (FastAPI, uvicorn, sqlalchemy[asyncio], asyncpg, alembic, pydantic-settings, passlib[bcrypt], python-jose[cryptography], boto3, httpx, redis, pytest, pytest-asyncio)
  - `app/main.py` (FastAPI app with `/health` endpoint and CORS)
  - `app/core/config.py`
  - `app/core/database.py` (Async engine, sessionmaker, Base, RLS session context helper `set_tenant_context(session, org_id, user_id, role)`)
  - `app/models/{iam,athletes,nutrition,gamification,sports_science,communication,audit}.py` implementing EVERY table from `docs/02_DATABASE_AND_API_SPEC.md`
  - `alembic.ini`, `alembic/env.py`, and initial migration `0001_initial_schema.py` including `pg_trgm` GIN index on `food_items.name_th`, `ENABLE` + `FORCE ROW LEVEL SECURITY` policies on all tenant-scoped tables, and non-superuser `sportscience_app` (`NOBYPASSRLS`) support.
  - `scripts/seed.py` (Idempotent seed script)
  - `scripts/export_openapi.py` (Exports FastAPI OpenAPI schema to `packages/contracts/openapi.json`)
  - `tests/conftest.py` & `tests/test_db_schema.py`
- **Frontend (`apps/web/`):**
  - Initialize Next.js 15 (App Router, TypeScript strict, Tailwind CSS, Lucide icons, Recharts, `npm`)
  - `src/styles/tokens.css` & `tailwind.config.ts` with exact tokens (`#101C2B`, `#F3F6F8`, `#FFFFFF`, `#1C9D91`, `#E6A23C`, `#D94848`) and `Inter` + `IBM Plex Sans Thai` fonts.
  - `src/app/layout.tsx` & `src/app/page.tsx` (clean Thai-primary system status landing page checking backend `/health`).
- **Contracts (`packages/contracts/`):**
  - `openapi.json` exported from FastAPI

## 2. Seed Data Requirements (`scripts/seed.py`)

Must be idempotent and use **synthetic demo data only**:

- 2 Organizations: Org A (`"Kasem Sports Science Center"`, `Asia/Bangkok`) and Org B (`"Test Isolation Club"`).
- 2 Teams in Org A (`Badminton National Dev`, `Indoor Volleyball`).
- 5 Users in Org A covering all 5 roles (`ORG_ADMIN`, `SPORTS_DIETITIAN`, `SC_COACH`, `SPORTS_SCIENCE_STAFF`, `ATHLETE`) + 1 Admin in Org B, with documented dev-only passwords.
- 5 Athlete Profiles (`ATH-2026-001` to `005`) with realistic synthetic Thai names, `athlete_anthropometry` history (`weight_kg`, `height_cm`, `body_fat_pct`, `ffm_kg`), `athlete_streaks` rows, care assignments, and varied `nutrition_display_mode`.
- **At least 60 realistic Thai & sports nutrition food items** in `food_items` with accurate per-100g macros, `state`, `raw_to_cooked_factor`, and Thai `household_servings` JSONB (`ทัพพี`, `จาน`, `ชาม`, `ช้อนกินข้าว`, `ชิ้น/ฝ่ามือ`, `สกู๊ป`). Include everyday Thai dishes and sports supplements with `supplement_meta` WADA/Informed-Sport fields.

## 3. Verification Criteria (Must Pass 100%)

1. Database & services running; `alembic upgrade head` executes with zero errors.
2. `python scripts/seed.py` runs twice cleanly with zero duplicate errors; verify `>= 60` rows in `food_items`.
3. `pytest tests/test_db_schema.py` passes:
   - All tables & constraints exist.
   - `training_sessions.srpe_load` auto-computes `duration_min * rpe_score`.
   - RLS blocks cross-organization reads under the `NOBYPASSRLS` role when tenant context is set to Org B.
4. `npx tsc --noEmit` and `npm run build` in `apps/web` pass with zero errors.
