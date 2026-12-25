# 01. Product Blueprint, UX/UI & Sports Nutrition Domain Engine

## 1. Product Vision & Modular Architecture

**SPORTSCIENCE OS — Athlete Intelligence Platform** (*One Athlete. One Data Ecosystem.*)  
A unified modular sports science platform where all 7 modules share the same `athlete_id` and `athlete_code`, governed by strict role-based access control:

| Module | Core Capabilities |
| --- | --- |
| **01. Nutrition (V1 Core)** | Athlete food logging (Photo/Text/Voice/DB), 2-stage AI analysis, Dietitian Split-View Review, Periodized Meal Plan Builder, Hydration/Sweat monitoring, Fueling Flame consistency streak |
| **02. Training** | Training schedule, session duration, Foster sRPE load, ACWR, estimated Exercise Energy Expenditure (EEE) |
| **03. Performance** | Standardized fitness testing (Handgrip, Sit-and-Reach, Reaction Time, CMJ/Jump, Sprint, Agility) |
| **04. Recovery** | Daily readiness check-in: Sleep hours/quality, Muscle Soreness, Fatigue, Mood, GI Distress flag |
| **05. Video Analysis** | External video analysis linkage (e.g., Sports Scout v2 tactical match & skill breakdowns) |
| **06. Assessment** | Structured evaluations, anthropometric history (InBody/Tanita/DXA/Skinfold), longitudinal reporting |
| **07. AI Intelligence** | Food recognition + clarification Q&A, Weekly Athlete Summary with provenance citations, cross-module anomaly flags |

## 2. User Roles & RBAC Privacy Wall Matrix (PDPA Section 26 Compliant)

Access requires 3 checks: **Tenant Isolation (`organization_id`)** + **Care Assignment (`athlete_care_assignments`)** + **Domain Scope Permission**.

| Resource / Action | ORG_ADMIN | SPORTS_DIETITIAN | SC_COACH | SPORTS_SCIENCE_STAFF | ATHLETE |
| --- | --- | --- | --- | --- | --- |
| Org / Teams / Users / API Keys | Full | None | None | None | None |
| Athlete Profile (Core) | Full | Read/Edit (Assigned) | Read (Team) | Read (Team) | Read/Edit Own |
| Detailed Food Logs (Photos/Meals) | Audit Only | **Full (Assigned)** | **Denied (Default)** | Summary Only | **Own Only** |
| Nutrition Summary / EA Flag | None | Full (Assigned) | **Read (Only if Consented)** | Read (Team) | Own Only |
| Meal Plan Builder & Publish | None | **Full (Assigned)** | Read Summary | Read Summary | Read Own |
| Medical / Clinical Notes (Red Flags) | None | Read (Nutrition-related) | Denied | Read (Authorized) | Own Consent |
| Training / Performance / Recovery | Read Aggregated | **Read Summary (for EA/Fueling)** | **Full (Team)** | **Full (Team)** | Log Own / Read |
| Chat / Feedback | None | Assigned Athletes | Assigned Athletes | Assigned Athletes | Assigned Staff |

"(Team)" and "(Assigned)" both mean the staff member has an `athlete_care_assignments` row for that athlete. There is no separate team membership, so a coach or staff member without a row cannot see the athlete at all.

## 3. UX/UI Screen Architecture

### 3.1 Desktop Navigation (Left Sidebar — Navy `#101C2B`)

Exact 9 menu items (filtered by role): `Overview`, `Athletes`, `Nutrition`, `Training`, `Performance`, `Recovery`, `Messages`, `Reports`, `Settings`.

### 3.2 Dietitian Dashboard (`/overview`)

- **Top KPI Strip (4 Cards):** Total Assigned Athletes, Active Logging Rate Today (%), Pending Review Queue (Amber when > 0), At-Risk Alerts (Red for LEA / Dehydration >2% / Missing logs >2 days).
- **2-Column Analytics Grid:**
  - *Left:* Team Compliance & Macro Adherence Trend (CHO & PRO vs target, filterable by team).
  - *Right:* Attention Queue (Prioritized: Red Clinical Alerts -> Amber Low-Confidence Food Logs -> Flame `AT_RISK` athletes with 1-tap **"ส่งแรงเติมไฟ"** nudge -> Unread Messages).
- **Bottom Section — Athlete Monitoring Table/Cards:** Athlete name, Today's Day Type, Food Log progress (3/4), Hydration, Fueling Flame pill (`12d` / `AT_RISK`), Status Badge (On Track, Review, Attention), Quick Review button.

### 3.3 Unified Athlete Profile (`/athletes/[id]`)

- **Sticky Header:** Name, `athlete_code`, Team/Sport, Position, Latest Weight + measured date, Care Status badge, Primary Dietitian, Blind-Calorie mode toggle, Gamification toggle/pause control, Quick Message CTA.
- **7 Role-Gated Tabs:** `Overview` | `Nutrition` | `Training` | `Performance` | `Recovery` | `Video` | `Communication`. (Tabs not returned in backend `allowed_tabs` MUST NOT render).

### 3.4 Dietitian Split-View Food Diary Review (`/nutrition/review`)

- **Left Rail:** Pending `DIETITIAN_REVIEW` queue sorted by urgency & low AI confidence.
- **Center Pane:** Zoomable meal photo, athlete raw text/voice transcript, Clarification Q&A answers.
- **Right Pane:** Editable matched food items from `food_items` with quick `-0.5`/`+0.5` Thai household unit steppers, swap food search, comparison against that meal slot's target (e.g., Post-Training PRO target), Thai quick-feedback chips, and single **"Verify & Send Feedback"** CTA (writes `verified_items`, sets `is_clinically_verified = true`, transitions to `FEEDBACK_SENT`, posts linked chat message, emits WebSocket push).

### 3.5 Meal Plan Builder (`/nutrition/plans/builder`)

- Athlete selector, Season Phase (`OFF_SEASON`..`TRANSITION`), Day Type preset picker.
- **Sticky Live Target Bar:** Real-time progress for CHO (g/kg), PRO (g/kg), FAT (g/kg), total kcal, Fluid (ml), plus **Protein Pacing Chart** across 4–5 meal slots.
- **Copy Plan with Auto-Rescaling:** Copy any Template or Athlete Plan to another athlete with `auto_scale_by_weight: true` (scales portions by `target_weight / source_weight` and snaps cleanly to `0.5` Thai household units).
- **Immutable Version History Drawer:** Shows every past version, effective dates, and `adjustment_reason`.

### 3.6 Athlete Mobile-First PWA (`/m/*`)

- **5-Tab Bottom Navigation:** `Home` | `Diary` | `Plan` | `Messages` | `Profile` + prominent Teal `#1C9D91` FAB (`บันทึกอาหาร`).
- **Home Screen:** Action-first daily checklist: `AthleteFlameCard` (Fuelly mascot + streak + today's goal), Today's Day Type card, Meal Timeline checklist, Quick Hydration buttons (`+250ml`, `+500ml`) + Urine Color Chart (1–8), 30-second Daily Recovery Check-in, Latest Dietitian feedback card with **"รับทราบ"** button.
- **Fast Food Logging Modal (`FastFoodLogger`):** 4 entry options (`ถ่ายภาพ`, `พิมพ์ชื่อ`, `พูด`, `ค้นหาฐานข้อมูล`) -> Clarification Step (max 2 quick-tap questions) -> Confirm Before Saving screen.

## 4. Sports Nutrition Domain Engine (Clinical Formulas)

### 4.1 Resting Metabolic Rate (RMR)

- **Primary — Cunningham (1980)** when `ffm_kg` is available: `RMR = 500 + (22 * ffm_kg)`
- **Fallback — Mifflin-St Jeor** when `ffm_kg` is null:
  - Male: `(10 * weight_kg) + (6.25 * height_cm) - (5 * age) + 5`
  - Female: `(10 * weight_kg) + (6.25 * height_cm) - (5 * age) - 161`

### 4.2 Energy Availability (EA) & RED-S Risk Screening

`EA = (Energy_Intake_kcal - EEE_kcal) / FFM_kg`

- `>= 45.0 kcal/kg FFM/day`: `OPTIMAL` (Teal)
- `30.0 – 44.9 kcal/kg FFM/day`: `CAUTION` (Amber)
- `< 30.0 kcal/kg FFM/day`: `LEA_RED_S_RISK` (Red — triggers Attention Queue alert)

### 4.3 Periodized Day-Type Presets (g/kg BW/day)

| Day Type | CHO (g/kg) | PRO (g/kg) | FAT (g/kg) | Focus |
| --- | --- | --- | --- | --- |
| `REST` | 3.0 – 4.0 (mid 3.5) | 1.6 – 2.0 (mid 1.8) | 1.0 – 1.2 (mid 1.1) | Recovery & micronutrients |
| `LIGHT` | 4.0 – 5.0 (mid 4.5) | 1.6 – 2.0 (mid 1.8) | 1.0 | Skill/technical work |
| `MODERATE` | 5.0 – 7.0 (mid 6.0) | 1.6 – 2.2 (mid 1.9) | 0.8 – 1.0 (mid 0.9) | Standard 1-hr training |
| `HEAVY` | 7.0 – 10.0 (mid 8.5) | 1.8 – 2.2 (mid 2.0) | 0.8 – 1.0 (mid 0.9) | Double session / 2–3+ hrs |
| `COMPETITION` | 6.0 – 10.0 (mid 8.0) | 1.6 – 1.8 (mid 1.7) | 0.6 – 0.8 (mid 0.7) | Low residue, easily digestible |
| `CARB_LOAD` | 8.0 – 12.0 (mid 10.0) | 1.4 – 1.6 (mid 1.5) | 0.5 – 0.8 (mid 0.6) | 36–48h glycogen supercompensation |
| `TRAVEL` | 4.0 – 5.0 (mid 4.5) | 1.6 – 2.0 (mid 1.8) | 0.9 | Hydration + GI comfort |

### 4.4 Nutrient Timing & Protein Pacing

- **Meal slots:** `BREAKFAST`, `MORNING_SNACK`, `LUNCH`, `PRE_TRAINING`, `INTRA_TRAINING`, `POST_TRAINING`, `DINNER`, `PRE_SLEEP`.
- `PRE_TRAINING` (1–4h prior): 1–4 g/kg CHO, low fat, low fiber.
- `INTRA_TRAINING` (>60–90 min): 30–90 g/hr CHO + sodium/fluid.
- `POST_TRAINING` (0–2h post): 1.0–1.2 g/kg CHO + 0.3–0.4 g/kg PRO (~2.5–3.0 g Leucine threshold).
- `PRE_SLEEP`: 30–40 g slow-digesting protein on heavy training days.
- **Protein Pacing:** Evaluate per-meal protein against `0.3 – 0.4 g/kg BW` across 4–5 meals.

### 4.5 Hydration & Sweat Rate

- `Dehydration % = ((pre_kg - post_kg) / pre_kg) * 100` (Flag Amber/Red if `> 2.0%`).
- `Sweat Rate (L/hr) = ((pre_kg - post_kg) + fluid_intake_L - urine_L) / duration_hr`.
- `Rehydration Target (ml) = (pre_kg - post_kg) * 1000 * 1.25` (range `125%–150%`).

### 4.6 Thai Food Localization, WADA Supplements & Blind-Calorie Modes

- Support `THAI_FCT`, `INMUCAL`, `USDA`, `ORG_CUSTOM`, and `SUPPLEMENT` sources, `raw_to_cooked_factor`, and Thai household units (`ทัพพี`, `ช้อนกินข้าว`, `จาน`, `ชาม`, `ชิ้น/ฝ่ามือ`, `สกู๊ป`).
- Store `supplement_meta` (`brand`, `certification` e.g. `INFORMED_SPORT` / `NSF_CERTIFIED`, `batch_no`) for anti-doping traceability.
- Respect `nutrition_display_mode` on all athlete views:
  - `FULL_MACROS`: Full kcal & gram breakdown.
  - `PORTION_BLOCKS`: Thai household units & Athlete's Plate proportions (**ZERO** kcal numbers shown).
  - `ADHERENCE_ONLY`: Meal checklist & dietitian notes only (**ZERO** kcal/macro numbers shown).
