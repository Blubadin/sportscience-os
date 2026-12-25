# 03. AI Intelligence Pipeline & Fueling Flame Gamification Spec

## 1. Food Log Workflow State Machine

```text
[DRAFT] ──(Athlete Submits)──► [SUBMITTED]
                                    │
                 (2-Stage AI Pipeline, web waits)
                                    ▼
                             [AI_PROCESSED]
                              /          \
        (Confidence < 0.80 or Qs)      (High confidence)
                 │                          │
                 ▼                          ▼
       [NEEDS_CLARIFICATION]        (Athlete Confirms)
         (Max 2 Quick-Tap Qs)               │
                 │                          │
          (Athlete Answers)                 │
                 └──────────────┬───────────┘
                                ▼
                       [DIETITIAN_REVIEW] (Attention Queue)
                                │
                 (Dietitian Verifies + Edits + Sends Feedback)
                                ▼
                         [FEEDBACK_SENT] (Push + Chat Card)
                                │
                    (Athlete Opens / Taps "รับทราบ")
                                ▼
                      [ATHLETE_ACKNOWLEDGED]
```

## 2. 2-Stage Hybrid AI Food Recognition Pipeline

Never let a Vision LLM guess final Thai food macros freehand:

1. **Stage 1 — Visual Decomposition (`vlm_adapter.py`):**
   - Provider-agnostic adapter interface with **Gemini** (`AI_PROVIDER=gemini`, `GEMINI_API_KEY`, `AI_MODEL`) and deterministic **`MockVLMAdapter`** (`AI_PROVIDER=mock`). Adding another provider also needs a new consent version that names it.
   - The adapter receives the photo bytes (JPEG, no metadata), meal slot, athlete note (max 500 chars) and food names under short keys. It never receives athlete identity, and prompts, photos and answers are never logged.
   - The model may pick a `food_key` from that list. The server checks the key; below 0.6 item confidence the choice is only a suggestion.
   - Strict Pydantic JSON output containing: `detected_items` (`label_th`, `cooking_method`, `estimated_grams`, `household_unit`, `confidence`), and `overall_confidence`.
   - Clarification questions are written by the server, not the AI (`nutrition/clarification.py`): at most **2**, `oil_usage` (only when a dish is `STIR_FRIED` or `FRIED`) and `portion_consumed`. Their numeric effects are fixed so the same answer always counts the same. **A sports dietitian must approve these values before real use:** oil less -5 g, normal 0, more +10 g fat; portion 0.5 / 0.8 / 1 / 1.5. Oil scales with the portion eaten.
2. **Stage 2 — Deterministic Nutrition Lookup (`food_recognition.py`):**
   - Match each `label_th` to `food_items` by exact name (ignoring spacing/case) or an approved alias in `food_matching.py`. **Never** count a fuzzy match towards totals.
   - Foods without a match go to `ai_raw_output.unmatched_items` with up to 3 `pg_trgm` suggestions for the athlete to pick from; the log moves to `NEEDS_CLARIFICATION` and responses carry `totals_incomplete = true` until they are replaced or the Dietitian verifies.
   - Compute macros deterministically from `food_items` per-100g values × grams.
   - Store Stage 1 + Stage 2 snapshot in `ai_raw_output`. **NEVER** set `is_clinically_verified = true`.
   - The athlete answers with `question_id` + `option_index` only. The server reads the effect from the stored `ai_raw_output` (portion multipliers multiply, fat deltas add; clamped to `0.1–2.0x` and `-25..+40 g`), then saves into `athlete_confirmed_items`. Clients never send multipliers or fat deltas.
   - `POST /food-logs/{id}/preview` returns the totals that `confirm` would store, using the same code and the athlete's display mode. It stores nothing.
   - `confirm` also takes `athlete_note` and `unresolved_foods` (AI labels the athlete ate but could not find). Both reach the dietitian in `clarification_qa`.
   - The oil effect is stored as `fat_adjustment_g` on one item. The dietitian keeps or removes it when verifying.
   - `POST /clarify` and `PATCH /confirm` finish the same way: `DIETITIAN_REVIEW`, one `MEAL_LOGGED` streak event, and `food_log.review_ready`.

### 2.1 Rules for sending a meal to an external AI

| Rule | Behavior |
| --- | --- |
| Switch | `AI_PHOTO_ENABLED=false` by default and as the kill switch (`503`). `gemini` without a key, or an enabled `mock` in production, stops the API from starting. |
| Adults only | Provider terms: athletes under 18 (organization timezone) cannot be registered (`422`) or analyzed (`403`). |
| Consent | Active `data_consents` row with `allow_ai_food_processing` **and** version `PDPA-v1.1` or later (`403`). Opt-in, never pre-ticked. Checked before sending and again before saving. |
| Quota | Redis, per organization day: 10 per athlete and 300 per organization by default (`429`). Redis down means no AI call (`503`). |
| Double tap | One running analysis per log (`409`). |
| Failure | `502` / `503` / `504`; the log stays `SUBMITTED` so the athlete can choose foods manually. Never fall back to mock. |
| Audit | `AI_FOOD_ANALYSIS_SENT` is committed before sending, then `_RECEIVED` (model, tokens) or `_FAILED`. No content is stored. |

V1 runs inside the request instead of `BackgroundTasks`, because background jobs are lost on restart. No database connection is held while waiting.

## 3. AI Weekly Athlete Summary Guardrails

- Aggregate 7-day food logs, verified vs. AI-estimated counts, hydration, and training sessions.
- **Rule 1 (Data Provenance):** Every bullet MUST cite concrete record counts/IDs and explicitly flag unverified AI entries.
- **Rule 2 (Verified vs Unverified Flag):** Always separate Dietitian-verified metrics from AI-estimated values.
- **Rule 3 (No Autonomous Clinical Prescription):** End with *Suggested Review* for the Dietitian & Coach — never autonomously diagnose deficiencies or alter active plans.

## 4. Clinically Safe Gamification ("Fueling Flame" Engine)

### 4.1 Design Principles

- **Daily Flame (not punitive hourly resets):** Increments `current_streak_days` once daily qualified actions reach `streak_min_logs_per_day` (default `2`) evaluated strictly in `organizations.timezone` (`Asia/Bangkok`), NEVER UTC.
- **Timing Sparks (`flame_points`):**
  - `MEAL_LOGGED`: `+15 pts`
  - `TIMING_BONUS` (`PRE_TRAINING` / `POST_TRAINING`): `+10 pts`
  - `HYDRATION_CHECKIN`: `+5 pts`
  - `RECOVERY_CHECKIN`: `+5 pts`
  - `FEEDBACK_ACKNOWLEDGED`: `+5 pts`
- **Recovery Shield (`freeze_shields_count`):** Starts with `1`; earns `+1` every 7 consecutive days (max `2`). Auto-consumed on a missed day to prevent demotivation.
- **Dietitian Pause Mode (`paused_until`):** Protects streak during injury, travel, or off-season without spending shields.
- **Clinical Opt-Out (`gamification_enabled`):** Dietitian can toggle off per athlete to protect athletes at risk of disordered eating — hiding all flame mascots, points, and streak alerts completely.

### 4.2 "Fuelly" Flat-Vector SVG Mascot States

Clean flat-vector animated SVG styled strictly in design tokens (`#101C2B`, `#1C9D91`, `#E6A23C`, `#8492A6`, `#E6F5F3`):

| `flame_state` | Visual Expression | Trigger Condition |
| --- | --- | --- |
| `UNLIT` | Slate-grey tiny ember (`#8492A6`), sleepy eyes | Start of day, 0 qualified actions yet |
| `IGNITED` | Warm amber flame (`#E6A23C`), cheerful smile, gentle bounce | Daily minimum met (1–6 days) |
| `BLAZING` | High-energy Teal flame (`#1C9D91`) with athlete headband | Hot streak (`>= 7` consecutive days) |
| `AT_RISK` | Shrinking amber flame, worried expression + midnight countdown | Past 20:00 local time and daily minimum not yet met |
| `FROZEN` | Calm flame inside soft-teal crystal shield (`#E6F5F3`) | Shield consumed or Dietitian Pause active |
| `EXTINGUISHED` | Gentle puff of smoke + warm ember + "จุดไฟใหม่วันนี้" button | Missed day with 0 shields (supportive tone, zero shaming) |
