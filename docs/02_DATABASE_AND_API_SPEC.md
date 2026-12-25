# 02. Database Schema, Multi-Tenant RLS & API Contracts

## 1. PostgreSQL 16 Schema (Core + Gamification + Sports Science)

Enable extensions: `pgcrypto` (or built-in `gen_random_uuid()`) and `pg_trgm` (for fuzzy Thai food search).  
Every tenant-scoped table MUST have PostgreSQL Row Level Security enabled with `ENABLE ROW LEVEL SECURITY` **and** `FORCE ROW LEVEL SECURITY`, using session variables:

- `app.current_org_id` (UUID text)
- `app.current_user_id` (UUID text)
- `app.current_role` (text)

> Note: Production & RLS tests MUST connect via a non-superuser role with `NOBYPASSRLS` (e.g., `sportscience_app`).

```sql
-- ==========================================
-- 1. CORE IAM, MULTI-TENANCY & PDPA CONSENT
-- ==========================================
CREATE TABLE organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    type TEXT CHECK (type IN ('CLUB', 'UNIVERSITY', 'NATIONAL_CENTER', 'ACADEMY')),
    timezone TEXT NOT NULL DEFAULT 'Asia/Bangkok',
    settings JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE teams (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    name TEXT NOT NULL,
    sport_type TEXT NOT NULL,
    season_phase TEXT CHECK (season_phase IN ('OFF_SEASON', 'PRE_SEASON', 'IN_SEASON', 'TAPER', 'COMPETITION', 'TRANSITION')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('ORG_ADMIN', 'SPORTS_DIETITIAN', 'SC_COACH', 'SPORTS_SCIENCE_STAFF', 'ATHLETE')),
    avatar_url TEXT,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE athlete_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID UNIQUE REFERENCES users(id),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_code TEXT NOT NULL,
    team_id UUID REFERENCES teams(id),
    position TEXT,
    date_of_birth DATE NOT NULL,
    biological_sex TEXT NOT NULL CHECK (biological_sex IN ('MALE', 'FEMALE')),
    care_status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (care_status IN ('ACTIVE', 'ATTENTION', 'INJURED', 'INACTIVE')),
    nutrition_display_mode TEXT NOT NULL DEFAULT 'FULL_MACROS' CHECK (nutrition_display_mode IN ('FULL_MACROS', 'PORTION_BLOCKS', 'ADHERENCE_ONLY')),
    gamification_enabled BOOLEAN NOT NULL DEFAULT true,
    streak_min_logs_per_day INT NOT NULL DEFAULT 2,
    dietary_restrictions JSONB NOT NULL DEFAULT '[]',
    allergies JSONB NOT NULL DEFAULT '[]',
    primary_dietitian_id UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, athlete_code)
);

CREATE TABLE athlete_care_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    staff_user_id UUID NOT NULL REFERENCES users(id),
    assignment_role TEXT NOT NULL,
    can_view_detailed_food_logs BOOLEAN NOT NULL DEFAULT false,
    can_view_nutrition_summary BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (athlete_id, staff_user_id)
);

CREATE TABLE data_consents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    consent_version TEXT NOT NULL,
    share_nutrition_summary_with_coach BOOLEAN NOT NULL DEFAULT false,
    allow_ai_food_processing BOOLEAN NOT NULL DEFAULT true,
    consented_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at TIMESTAMPTZ
);

CREATE TABLE athlete_anthropometry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    measured_at DATE NOT NULL,
    height_cm NUMERIC(5,2),
    weight_kg NUMERIC(5,2) NOT NULL,
    body_fat_pct NUMERIC(4,2),
    ffm_kg NUMERIC(5,2),
    muscle_mass_kg NUMERIC(5,2),
    method TEXT CHECK (method IN ('INBODY', 'TANITA', 'DXA', 'SKINFOLD', 'SCALE')),
    recorded_by UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ==========================================
-- 2. NUTRITION MODULE
-- ==========================================
CREATE TABLE food_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID REFERENCES organizations(id), -- NULL = Global DB (Thai FCT / INMUCAL / USDA)
    name_th TEXT NOT NULL,
    name_en TEXT,
    source TEXT NOT NULL CHECK (source IN ('THAI_FCT', 'INMUCAL', 'USDA', 'ORG_CUSTOM', 'SUPPLEMENT')),
    category TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'COOKED' CHECK (state IN ('RAW', 'COOKED', 'READY_TO_EAT', 'LIQUID')),
    raw_to_cooked_factor NUMERIC(4,2) DEFAULT 1.00,
    energy_kcal NUMERIC(7,2) NOT NULL,
    protein_g NUMERIC(6,2) NOT NULL,
    carbs_g NUMERIC(6,2) NOT NULL,
    fat_g NUMERIC(6,2) NOT NULL,
    fiber_g NUMERIC(6,2) DEFAULT 0,
    sodium_mg NUMERIC(7,2) DEFAULT 0,
    iron_mg NUMERIC(6,2),
    calcium_mg NUMERIC(7,2),
    vitamin_d_iu NUMERIC(7,2),
    leucine_g NUMERIC(5,2),
    household_servings JSONB NOT NULL DEFAULT '[]',
    supplement_meta JSONB,
    is_verified BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE nutrition_plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID REFERENCES athlete_profiles(id), -- NULL when Master Template
    is_template BOOLEAN NOT NULL DEFAULT false,
    template_name TEXT,
    title TEXT NOT NULL,
    season_phase TEXT NOT NULL,
    day_type TEXT NOT NULL CHECK (day_type IN ('REST', 'LIGHT', 'MODERATE', 'HEAVY', 'COMPETITION', 'CARB_LOAD', 'TRAVEL')),
    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')),
    version_number INT NOT NULL DEFAULT 1,
    parent_plan_id UUID REFERENCES nutrition_plans(id),
    reference_weight_kg NUMERIC(5,2) NOT NULL,
    target_kcal NUMERIC(7,2) NOT NULL,
    target_cho_g_per_kg NUMERIC(4,2) NOT NULL,
    target_pro_g_per_kg NUMERIC(4,2) NOT NULL,
    target_fat_g_per_kg NUMERIC(4,2) NOT NULL,
    target_fluid_ml INT NOT NULL,
    adjustment_reason TEXT,
    effective_from DATE,
    effective_to DATE,
    created_by UUID NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE nutrition_plan_meals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    plan_id UUID NOT NULL REFERENCES nutrition_plans(id) ON DELETE CASCADE,
    meal_slot TEXT NOT NULL CHECK (meal_slot IN ('BREAKFAST', 'MORNING_SNACK', 'LUNCH', 'PRE_TRAINING', 'INTRA_TRAINING', 'POST_TRAINING', 'DINNER', 'PRE_SLEEP')),
    scheduled_time TIME,
    sort_order INT NOT NULL,
    dietitian_notes TEXT,
    items JSONB NOT NULL DEFAULT '[]'
);

CREATE TABLE food_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    log_date DATE NOT NULL,
    logged_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    meal_slot TEXT NOT NULL,
    input_method TEXT NOT NULL CHECK (input_method IN ('PHOTO', 'TEXT', 'VOICE', 'DB_SEARCH')),
    photo_urls JSONB NOT NULL DEFAULT '[]',
    raw_athlete_input TEXT,
    workflow_status TEXT NOT NULL DEFAULT 'SUBMITTED' CHECK (
        workflow_status IN ('DRAFT', 'SUBMITTED', 'AI_PROCESSED', 'NEEDS_CLARIFICATION', 'DIETITIAN_REVIEW', 'FEEDBACK_SENT', 'ATHLETE_ACKNOWLEDGED')
    ),
    ai_raw_output JSONB,
    ai_confidence_score NUMERIC(4,3),
    clarification_qa JSONB,
    athlete_confirmed_items JSONB,
    verified_items JSONB,
    is_clinically_verified BOOLEAN NOT NULL DEFAULT false,
    total_kcal NUMERIC(7,2) DEFAULT 0,
    total_pro_g NUMERIC(6,2) DEFAULT 0,
    total_cho_g NUMERIC(6,2) DEFAULT 0,
    total_fat_g NUMERIC(6,2) DEFAULT 0,
    total_sodium_mg NUMERIC(7,2) DEFAULT 0,
    reviewed_by UUID REFERENCES users(id),
    reviewed_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE hydration_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    log_date DATE NOT NULL,
    fluid_ml INT NOT NULL DEFAULT 0,
    sodium_mg INT DEFAULT 0,
    urine_color_score INT CHECK (urine_color_score BETWEEN 1 AND 8),
    pre_session_weight_kg NUMERIC(5,2),
    post_session_weight_kg NUMERIC(5,2),
    session_duration_min INT,
    calculated_sweat_rate_l_hr NUMERIC(4,2),
    dehydration_pct NUMERIC(4,2),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ==========================================
-- 3. GAMIFICATION ("FUELING FLAME" STREAK ENGINE)
-- ==========================================
CREATE TABLE athlete_streaks (
    athlete_id UUID PRIMARY KEY REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id),
    current_streak_days INT NOT NULL DEFAULT 0,
    longest_streak_days INT NOT NULL DEFAULT 0,
    flame_points INT NOT NULL DEFAULT 0,
    freeze_shields_count INT NOT NULL DEFAULT 1,
    flame_state TEXT NOT NULL DEFAULT 'UNLIT' CHECK (
        flame_state IN ('UNLIT', 'IGNITED', 'BLAZING', 'AT_RISK', 'FROZEN', 'EXTINGUISHED')
    ),
    today_qualified_actions INT NOT NULL DEFAULT 0,
    last_qualified_date DATE,
    last_activity_at TIMESTAMPTZ,
    paused_until DATE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE streak_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    event_date DATE NOT NULL,
    event_type TEXT NOT NULL CHECK (
        event_type IN (
            'MEAL_LOGGED', 'TIMING_BONUS', 'HYDRATION_CHECKIN',
            'RECOVERY_CHECKIN', 'FEEDBACK_ACKNOWLEDGED',
            'SHIELD_EARNED', 'SHIELD_CONSUMED', 'DIETITIAN_PAUSED',
            'DIETITIAN_NUDGE', 'STREAK_RESET'
        )
    ),
    points_delta INT NOT NULL DEFAULT 0,
    streak_days_after INT NOT NULL,
    ref_entity_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX uq_streak_events_idempotent
    ON streak_events (athlete_id, event_type, ref_entity_id)
    WHERE ref_entity_id IS NOT NULL;

-- ==========================================
-- 4. SPORTS SCIENCE & INTEGRATIONS
-- ==========================================
CREATE TABLE training_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    session_date DATE NOT NULL,
    session_type TEXT NOT NULL,
    duration_min INT NOT NULL,
    rpe_score INT CHECK (rpe_score BETWEEN 1 AND 10),
    srpe_load INT GENERATED ALWAYS AS (duration_min * rpe_score) STORED,
    estimated_eee_kcal NUMERIC(7,2),
    external_source TEXT DEFAULT 'MANUAL',
    external_ref_id TEXT,
    video_analysis_url TEXT,
    metrics JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX uq_training_external_ref
    ON training_sessions (organization_id, external_source, external_ref_id)
    WHERE external_ref_id IS NOT NULL;

CREATE TABLE performance_tests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    test_date DATE NOT NULL,
    test_type TEXT NOT NULL, -- 'HANDGRIP', 'SIT_AND_REACH', 'REACTION_TIME', 'CMJ', 'SPRINT_20M', 'AGILITY'
    value NUMERIC(8,3) NOT NULL,
    unit TEXT NOT NULL,
    percentile_norm NUMERIC(5,2),
    notes TEXT,
    recorded_by UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE recovery_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    log_date DATE NOT NULL,
    sleep_hours NUMERIC(4,2),
    sleep_quality INT CHECK (sleep_quality BETWEEN 1 AND 5),
    muscle_soreness INT CHECK (muscle_soreness BETWEEN 1 AND 5),
    fatigue_score INT CHECK (fatigue_score BETWEEN 1 AND 5),
    mood_score INT CHECK (mood_score BETWEEN 1 AND 5),
    gi_distress_flag BOOLEAN DEFAULT false,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (athlete_id, log_date)
);

CREATE TABLE integration_api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    name TEXT NOT NULL,
    source_system TEXT NOT NULL, -- 'SPORTS_SCOUT_V2'
    key_prefix TEXT NOT NULL,
    key_hash TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_by UUID REFERENCES users(id),
    last_used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ==========================================
-- 5. COMMUNICATION, ALERTS & AUDIT LOGS
-- ==========================================
CREATE TABLE messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    athlete_id UUID NOT NULL REFERENCES athlete_profiles(id) ON DELETE CASCADE,
    sender_id UUID NOT NULL REFERENCES users(id),
    linked_entity_type TEXT,
    linked_entity_id UUID,
    body TEXT NOT NULL,
    attachments JSONB DEFAULT '[]',
    read_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    recipient_user_id UUID NOT NULL REFERENCES users(id),
    severity TEXT NOT NULL DEFAULT 'INFO' CHECK (severity IN ('INFO', 'AMBER', 'RED')),
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    linked_entity_type TEXT,
    linked_entity_id UUID,
    read_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_logs (
    id BIGSERIAL PRIMARY KEY,
    organization_id UUID NOT NULL,
    actor_user_id UUID NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id UUID NOT NULL,
    before_state JSONB,
    after_state JSONB,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

## 2. Core REST & WebSocket API Contracts (`/api/v1`)

- **IAM & Consent:** `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me`, `POST /iam/invite`, `GET/POST /athletes/{id}/consents`
- **Athletes & Anthropometry:** `GET/POST /athletes`, `GET /athletes/{id}/profile`, `PATCH /athletes/{id}/display-mode`, `GET/POST /athletes/{id}/anthropometry`
- **Care Team (ORG_ADMIN):** `GET /athletes/care-team/assignable-staff`, `GET /athletes/{id}/care-team`, `PUT/DELETE /athletes/{id}/care-team/{staff_user_id}`. Removing the primary dietitian also clears `primary_dietitian_id`.
- **Nutrition Core:** `GET /foods/search?q=&source=&limit=20`, `POST /foods/custom`, `POST /athletes/{id}/food-logs`, `PATCH /food-logs/{log_id}/confirm`, `GET /nutrition/review-queue`, `POST /food-logs/{log_id}/verify`, `POST /food-logs/{log_id}/acknowledge`, `GET/POST /athletes/{id}/hydration-logs`
- **Meal Photos:** `POST /athletes/{id}/food-logs/upload-photo` re-encodes the image to JPEG (max 1600 px, all EXIF/GPS removed) and returns `object_key`; `503` when storage is down. `POST /athletes/{id}/food-logs` takes `photo_keys` (max 5, own athlete only). `food_logs.photo_urls` stores object keys; responses return fresh signed URLs (1 hour) in `photo_urls`. `ai_raw_output` and `ai_confidence_score` are server-owned and rejected with `422`.
- **AI Food Logs:** `GET /ai/athletes/{id}/photo-status` (`AVAILABLE`, `OFF`, `AGE`, `CONSENT`), `POST /food-logs/{log_id}/preview`, `POST /ai/food-logs/{log_id}/analyze`, `POST /ai/food-logs/{log_id}/clarify` with `{"answers": [{"question_id", "option_index"}]}`; the same list is accepted as `clarification_answers` by `PATCH /food-logs/{log_id}/confirm`.
- **Nutrition Plans:** `POST /nutrition-plans`, `PUT /nutrition-plans/{plan_id}`, `POST /nutrition-plans/{plan_id}/copy`, `GET /athletes/{id}/plans/active`, `GET /athletes/{id}/plans/history`
- **Gamification:** `GET /athletes/{id}/streak`, `PATCH /athletes/{id}/streak/settings`, `POST /athletes/{id}/streak/nudge`, `POST /internal/gamification/run-rollover`
- **AI & Dashboard:** `GET /dashboard/dietitian/overview`, `POST /ai/athletes/{id}/weekly-summary`
- **Sports Science:** `GET/POST /athletes/{id}/training-sessions`, `GET/POST /athletes/{id}/performance-tests`, `GET/POST /athletes/{id}/recovery-logs`
- **Real-time WebSocket:** `WS /api/v1/ws/organizations/{org_id}/events` (events: `food_log.ai_processed`, `food_log.status_changed`, `food_log.review_ready`, `message.created`, `plan.published`, `streak.updated`). Each event is delivered only to connected users who pass `verify_athlete_access` for that athlete and the event's scope (`EVENT_SCOPES` in `ws_manager.py`), checked per event; Sports Scout alerts go only to the primary dietitian.

## 3. Sports Scout v2 Webhook Integration Contract

**Endpoint:** `POST /api/v1/integrations/sports-scout/sessions`  
**Header:** `X-API-Key: <org_sports_scout_api_key>`

```json
{
  "external_session_id": "scout_v2_match_20261223_001",
  "athlete_code": "ATH-2026-001",
  "sport": "BADMINTON",
  "session_type": "MATCH",
  "started_at": "2026-12-23T14:00:00+07:00",
  "duration_min": 68,
  "intensity_summary": {
    "total_rallies": 94,
    "active_play_min": 29.5,
    "high_intensity_bouts": 38,
    "estimated_eee_kcal": 640
  },
  "video_analysis_url": "https://scout.internal/matches/20261223_001",
  "key_tags": ["HIGH_LATERAL_LOAD", "3_SET_MATCH"]
}
```

### Automated Post-Ingestion Behavior

1. Upsert into `training_sessions` idempotently using `(organization_id, 'SPORTS_SCOUT_V2', external_session_id)`.
2. Recalculate the athlete's Energy Availability (EA) for `session_date`.
3. If `estimated_eee_kcal > planned_eee + 300` OR resulting `EA < 30.0 kcal/kg FFM`, automatically create an Amber/Red `notifications` alert for the assigned Dietitian's Attention Queue and broadcast via WebSocket suggesting a Post-Training Recovery CHO adjustment.
