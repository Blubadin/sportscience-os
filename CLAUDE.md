# CLAUDE.md — SPORTSCIENCE OS Engineering Rules

**SPORTSCIENCE OS — Athlete Intelligence Platform** (*One Athlete. One Data Ecosystem.*)

This file is the single source of truth for engineering rules, domain guardrails, and verification standards across all sprints.

> **Public Repository Notice:** This repository is public. All seed data (`"Kasem Sports Science Center"`, `"Test Isolation Club"`, athletes, food logs, and dev credentials) is **100% synthetic demo data**. Never commit real personal health information (PDPA sensitive data), API keys, tokens, or production passwords.

## 1. Architecture & Stack

- **Monorepo Layout:**
  - `apps/web/` — Next.js 15 (App Router, TypeScript strict mode, Tailwind CSS, shadcn/ui, Lucide icons, Recharts). Managed with `npm`.
    - Desktop Dashboard (`src/app/(dashboard)/*`): Dietitian, Coach, Staff, Admin.
    - Athlete Mobile-First PWA (`src/app/(athlete)/*`): 5-tab bottom nav + prominent Teal FAB (`บันทึกอาหาร`).
  - `apps/api/` — Python 3.12, FastAPI, SQLAlchemy 2.0 (async + `asyncpg`), Alembic, Pydantic v2, JWT + bcrypt. Managed with `pyproject.toml` / `pip`.
    - Modular Monolith organized by domain (`iam`, `athletes`, `nutrition`, `gamification`, `ai_intelligence`, `communication`, `sports_science`, `integrations`, `dashboard`) sharing a unified `athlete_id` and `athlete_code`.
  - `packages/contracts/` — OpenAPI JSON schema export + shared TypeScript type definitions generated from FastAPI.
  - `docker-compose.yml` — PostgreSQL 16 (with `pg_trgm`), Redis 7, MinIO S3-compatible storage (bucket: `sportscience-media`).
- **Async & Real-Time:** FastAPI `BackgroundTasks` (V1) + Redis Pub/Sub backing WebSocket Manager (`WS /api/v1/ws/organizations/{org_id}/events`).
- **AI Provider Strategy:** Provider-agnostic `vlm_adapter.py` with **Gemini API** (`GEMINI_API_KEY`) as primary provider, OpenAI API optional, and deterministic `MockVLMAdapter` (`AI_PROVIDER=mock`) for CI/tests.
- **Language Policy:** UI text is **Thai-primary** (retaining standard English sports-science abbreviations such as `RMR`, `EA`, `sRPE`, `ACWR`, `CHO`, `PRO`, `FAT`). Code, identifiers, API routes, migrations, and technical documentation are English.

## 2. Visual Design System (Professional Sports Technology)

Minimalist, high whitespace, zero neon colors, color reserved strictly for semantic status and key data.

- Primary Navy: `#101C2B` (hover: `#1A2B40`)
- Workspace Canvas: `#F3F6F8` | Card Surface: `#FFFFFF` | Hairline Border: `#E2E8F0`
- Semantic Teal (On Track / Verified / Optimal EA / Primary CTA): `#1C9D91` (soft: `#E6F5F3`)
- Semantic Amber (Needs Review / AI Unverified / Caution EA): `#E6A23C` (soft: `#FDF6EC`)
- Semantic Red (Low EA / RED-S Risk / Severe Dehydration >2% / Alert): `#D94848` (soft: `#FDECEC`)
- Text Primary: `#101C2B` | Secondary: `#526071` | Muted: `#8492A6`
- Typography: `Inter` + `IBM Plex Sans Thai`; enforce `font-variant-numeric: tabular-nums` on all numeric metrics.

## 3. Non-Negotiable Domain & Security Guardrails

1. **Multi-Tenant & RBAC Privacy Wall (PDPA Section 26):**
   - Every tenant-scoped database table MUST carry `organization_id` and have PostgreSQL `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` scoped by session variables `app.current_org_id`, `app.current_user_id`, and `app.current_role`.
   - RLS verification tests MUST execute under a non-superuser `NOBYPASSRLS` application role (never the superuser owner alone).
   - Every FastAPI query MUST enforce 3 layers: Tenant Isolation (`organization_id`) + Care Assignment (`athlete_care_assignments`) + Domain Scope Permission. Never rely solely on hiding buttons in the frontend.
   - `SC_COACH` calling detailed food logs MUST receive `403 Forbidden`. `SC_COACH` viewing nutrition summary requires active `data_consents.share_nutrition_summary_with_coach = true`.
2. **3-Layer Food Log Immutability:**
   - NEVER overwrite `ai_raw_output` or `athlete_confirmed_items` on `food_logs`.
   - Dietitian edits write exclusively to `verified_items`, set `is_clinically_verified = true`, record `reviewed_by` / `reviewed_at`, and append to `audit_logs`.
3. **AI Separation & Safety:**
   - AI outputs MUST NEVER set `is_clinically_verified = true` or autonomously diagnose deficiencies or alter active nutrition plans.
   - Never let a Vision LLM estimate final Thai food macros freehand: always use the 2-stage hybrid pipeline (Stage 1 visual decomposition -> Stage 2 deterministic lookup against `food_items`).
   - Weekly AI Summaries MUST cite concrete record counts/IDs, distinguish verified vs. AI-estimated entries, and end with *Suggested Review*.
4. **Sports Nutrition Precision:**
   - All macro targets MUST be stored and calculated in `g/kg BW/day` linked to `athlete_anthropometry` history (Cunningham 1980 when `ffm_kg` is available; Mifflin-St Jeor fallback).
   - Support localized Thai household serving units (`ทัพพี`, `ช้อนกินข้าว`, `จาน`, `ชาม`, `ชิ้น/ฝ่ามือ`, `สกู๊ป`) and `raw_to_cooked_factor`.
   - Respect `athlete_profiles.nutrition_display_mode` (`FULL_MACROS`, `PORTION_BLOCKS`, `ADHERENCE_ONLY`) across all athlete views — zero kcal numbers in `PORTION_BLOCKS`, zero kcal/macro numbers in `ADHERENCE_ONLY`.
5. **Clinically Safe Gamification ("Fueling Flame" Streak Engine):**
   - Evaluate streaks strictly in `organizations.timezone` (default `Asia/Bangkok`), NEVER UTC.
   - Daily fueling consistency (default `streak_min_logs_per_day = 2` qualified actions) + bonus `flame_points`; zero punitive hourly resets.
   - Support automatic `freeze_shields_count` consumption (starts at 1; +1 every 7-day milestone, max 2) and Dietitian `paused_until`.
   - Strictly respect `athlete_profiles.gamification_enabled`: when `false`, hide all flame mascots, streak counters, points, and streak alerts completely.
6. **Versioning & Auditability:**
   - Never destroy historical `nutrition_plans`; edits create a new row with incremented `version_number`, `parent_plan_id`, and `adjustment_reason`, archiving the prior version and logging to `audit_logs`.
7. **GitHub Workflow & Testing Policy:**
   - Work sprint-by-sprint using dedicated feature branches and Pull Requests targeting `main` (linked to the matching Sprint GitHub Issue).
   - No TODO stubs in core domain logic, RBAC guards, or database migrations.
   - Every sprint MUST pass `alembic upgrade head`, idempotent `scripts/seed.py`, `pytest`, `npx tsc --noEmit`, and `npm run build` before PR merge.
