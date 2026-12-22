# Sprint 2.5: Fueling Flame Gamification, Streak Engine & Fuelly Mascot UI

Read `CLAUDE.md` and `docs/03_AI_PIPELINE_AND_GAMIFICATION_SPEC.md` first.

## 1. Files to Create / Update

- **Backend (`apps/api/`):**
  - `app/modules/gamification/engine.py`:
    - `record_activity(db, athlete_id, event_type, ref_entity_id=None, occurred_at=None)` evaluated strictly in `organizations.timezone` (`ZoneInfo`), idempotent via `uq_streak_events_idempotent`, awards points (`MEAL_LOGGED: +15`, `TIMING_BONUS: +10`, `HYDRATION_CHECKIN: +5`, `RECOVERY_CHECKIN: +5`, `FEEDBACK_ACKNOWLEDGED: +5`), increments `current_streak_days` when `today_qualified_actions >= streak_min_logs_per_day`, grants `+1` shield every 7-day multiple (max 2), sets `BLAZING` at `>= 7` days, emits WebSocket `streak.updated`.
    - `evaluate_daily_rollover(db, org_id, now_utc=None)`:
      - At/after `20:00` local time: flags unfulfilled active athletes as `AT_RISK` + reminder notification.
      - On new day rollover for missed yesterday: checks `paused_until` (`FROZEN`, no shield spent) -> else `freeze_shields_count > 0` (`FROZEN`, shield `-1`) -> else resets `current_streak_days = 0` (`EXTINGUISHED`).
  - `app/modules/gamification/router.py`:
    - `GET /api/v1/athletes/{athlete_id}/streak` (returns `{ enabled: false }` when `gamification_enabled` is false)
    - `PATCH /api/v1/athletes/{athlete_id}/streak/settings` (Dietitian toggle/pause/min-logs)
    - `POST /api/v1/athletes/{athlete_id}/streak/nudge` (1-tap **"ส่งแรงเติมไฟ"** push notification; rate-limited max 1/athlete/day -> `429`)
    - `POST /api/v1/internal/gamification/run-rollover`
  - Hook `record_activity` into confirm food log, hydration-logs, and acknowledge feedback endpoints.
  - Surface `current_streak_days`, `flame_state`, and `AT_RISK` nudge actions in `GET /api/v1/dashboard/dietitian/overview`.
  - `tests/test_gamification_streak.py`
- **Frontend (`apps/web/`):**
  - `src/components/gamification/FuellyMascot.tsx` (Custom clean flat-vector animated SVG mascot supporting all 6 states: `UNLIT`, `IGNITED`, `BLAZING`, `AT_RISK`, `FROZEN`, `EXTINGUISHED` in design tokens)
  - `src/components/gamification/AthleteFlameCard.tsx` (Hero card in `/m/home` with mascot, streak count, points, shields, daily progress bar, 7-day mini calendar, celebration pulse toast; returns `null` if `gamification_enabled === false`)
  - Update `/overview` Athlete Monitoring table with compact flame pill + 1-click **"ส่งแรงเติมไฟ"** nudge button in Attention Queue.
  - Update `/athletes/[id]` header/settings drawer with Dietitian controls for `gamification_enabled` and `paused_until`.

## 2. Verification Criteria (Must Pass 100%)

1. `pytest tests/test_gamification_streak.py` passes:
   - 2 meals on same Bangkok day ignites flame (`current_streak_days = 1`, `IGNITED`) and is idempotent on duplicate `food_log_id`.
   - Timezone test: `23:30 Asia/Bangkok` (`16:30 UTC`) counts for that Thai calendar day.
   - 7 consecutive days sets `BLAZING` and grants `+1` shield (capped at 2).
   - Missed day with 1 shield -> consumes shield, preserves streak, `FROZEN`.
   - Missed day with 0 shields & no pause -> resets to 0, `EXTINGUISHED`.
   - Missed day under `paused_until` -> preserves streak without consuming shield.
   - `gamification_enabled = false` returns `{ enabled: false }` and skips alerts.
   - 2nd Dietitian nudge on same day returns `429`.
2. `npx tsc --noEmit` and `npm run build` in `apps/web` pass with zero errors.
