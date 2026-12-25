# แผนแก้บั๊ก Sprint 3 และ Sprint 4 (sportscience-os)

- Repo: `Blubadin/sportscience-os` (public)
- วันที่ตรวจ: 2026-12-25
- โค้ดที่ตรวจ: Sprint 3 = `8d26c4c`, Sprint 4 = `7147c90`
- "ยืนยันแล้ว" = ยิง API จริงบนโค้ด Sprint 4 กับ PostgreSQL 16 แล้วเห็นอาการ / "อ่านโค้ด" = ยังไม่ได้ยิงทดสอบ
- ตัวอย่างโค้ดในแผนเป็นแนวทาง ยังไม่ได้รัน ให้ปรับตามโค้ดจริงได้ แต่พฤติกรรมต้องตรงตาม "ผลที่ต้องได้"

## 1. เป้าหมายและขอบเขต

แก้ 3 กลุ่ม พร้อมเทสต์ที่จับบั๊กได้จริง และให้ CI รันกับ PR ทุกตัว

| กลุ่ม | เรื่อง | Branch ที่แก้ | PR |
|---|---|---|---|
| CI | CI ไม่รันกับ PR ที่ไม่ได้ชี้เข้า `main` | `feat/sprint-3-ai-meal-plan` | #11 |
| A | ข้อมูลโภชนาการเห็นได้เกินสิทธิ์ | A1–A4 ใน Sprint 3, A5 ใน Sprint 4 | #11, #12 |
| B | AI เขียนทับผลที่นักโภชนาการรับรองแล้ว | `feat/sprint-3-ai-meal-plan` | #11 |
| C | Webhook Sports Scout คำนวณและแจ้งเตือนผิด | `feat/sprint-4-sports-science-scout` | #12 |

**ห้ามทำในงานนี้**
- ห้าม merge PR, ห้าม push ตรงเข้า `main`, ห้าม force-push, ห้ามเปลี่ยน base ของ PR
- ห้ามแก้เทสต์เดิมให้หลวมลงเพื่อให้ผ่าน
- ห้ามเพิ่ม migration (งานนี้ไม่ต้องเปลี่ยน schema) ถ้าคิดว่าจำเป็นให้หยุดแล้วถาม
- ห้ามใส่ข้อมูลนักกีฬาจริง, API key หรือรหัสผ่านจริง เพราะ repo เป็น public
- ห้ามแก้เรื่องในหัวข้อ 8 ให้รายงานอย่างเดียว

## 2. ลำดับงาน

ต้องทำ Sprint 3 ให้เสร็จก่อน เพราะ branch ของ Sprint 4 ต่อยอดจาก Sprint 3

1. อ่าน `CLAUDE.md`, `docs/01_PRODUCT_AND_NUTRITION_SPEC.md` หัวข้อ 2 และ `docs/02_DATABASE_AND_API_SPEC.md` หัวข้อ 3
2. `git fetch origin` แล้วเช็กว่าหัว branch ยังเป็น commit ข้างบน ถ้าไม่ใช่ ให้อ่านส่วนที่เปลี่ยนก่อนเริ่ม
3. รันเทสต์เดิมให้ผ่านก่อน (ที่ตรวจไว้: Sprint 3 = 33 ผ่าน, Sprint 4 = 36 ผ่าน)
4. checkout `feat/sprint-3-ai-meal-plan` แล้วทำ CI, A1–A4, B
   - แต่ละข้อ: เขียนเทสต์ก่อน ดูว่า **ไม่ผ่าน** แล้วค่อยแก้ให้ผ่าน
5. ตรวจตามหัวข้อ 7 แล้ว push
6. checkout `feat/sprint-4-sports-science-scout` แล้ว `git merge origin/feat/sprint-3-ai-meal-plan` (ใช้ merge ไม่ใช้ rebase)
   - ถ้า `packages/contracts/openapi.json` ชน ให้สร้างใหม่ด้วยสคริปต์ ไม่แก้มือ
7. ทำ A5 และ C ตรวจตามหัวข้อ 7 แล้ว push
8. ส่งรายงานตามหัวข้อ 7

แยก commit ตามกลุ่ม เช่น `fix(rbac): ...`, `fix(ai): ...`, `fix(integrations): ...`, `ci: ...`

## 3. CI

**ไฟล์:** `.github/workflows/ci.yml`

**สาเหตุ:** `pull_request.branches: [main]` ทำให้ PR #11 (ชี้เข้า Sprint 2.5) และ PR #12 (ชี้เข้า Sprint 3) ไม่เคยรัน CI

**แก้:** ลบตัวกรอง branch ของ `pull_request` แต่คงของ `push` ไว้

```yaml
on:
  push:
    branches: [main]
  pull_request:
```

**ผลที่ต้องได้:** หลัง push ทั้ง PR #11 และ #12 มี CI รันครบ 2 job และผ่าน

## 4. กลุ่ม A: สิทธิ์เข้าถึงข้อมูลโภชนาการ

### กติกาที่ใช้ตัดสิน

ตาราง RBAC ใน spec ให้โค้ชและ staff เห็นแผนอาหารแบบ "Read Summary" แต่ระบบยังไม่มี endpoint แบบสรุป รอบนี้จึงเลือกทางที่ปลอดภัยกว่า คือปิดแผนฉบับเต็มไว้ก่อน

| ข้อมูล | ORG_ADMIN | DIETITIAN (ที่ดูแล) | DIETITIAN (ไม่ได้ดูแล) | SC_COACH มี consent | SC_COACH ไม่มี consent | STAFF | ATHLETE (ของตัวเอง) |
|---|---|---|---|---|---|---|---|
| แผนอาหารฉบับเต็ม (active, history) | 403 | 200 | 403 | 403 | 403 | 403 | 200 ตาม display mode |
| ข้อมูลโภชนาการใน cross-module | ซ่อน | เห็น | 403 ทั้ง endpoint | เห็น | ซ่อน | เห็น | เห็นตาม display mode |
| training, recovery, performance ใน cross-module | เห็น | เห็น | 403 ทั้ง endpoint | เห็น | เห็น | เห็น | เห็น |
| AI weekly summary | 403 | 200 | 403 | 403 | 403 | 200 | 403 |

### A1. แผนอาหารรั่วถึงโค้ชและแอดมิน (ยืนยันแล้ว)

**ไฟล์:** `apps/api/app/modules/nutrition/plan_service.py` ฟังก์ชัน `get_active_plan`, `get_plan_history`

**อาการ:** โค้ชและแอดมินเรียก `/athletes/{ATH-002}/plans/active` และ `/plans/history` ได้ 200 โดย `/plans/active` แสดงรายการอาหาร, kcal และ macro ครบ ทั้งที่ ATH-002 ไม่ได้ให้ consent

**สาเหตุ:** ตรวจสิทธิ์ด้วย scope `profile_core` ซึ่งกว้างเกินไป

**แก้:** เปลี่ยน scope เป็น `"meal_plan"` ทั้งสองฟังก์ชัน scope นี้ใน `core/rbac.py` ให้ผลตรงกับตารางข้างบนอยู่แล้ว จึงไม่ต้องแก้ `rbac.py`

**ฝั่งเว็บ:** `nutrition/plans/builder/page.tsx` เรียก `/plans/history` ถ้าผู้ใช้ได้ 403 ต้องแสดงข้อความว่าไม่มีสิทธิ์ ห้ามเกิด unhandled error

### A2. คัดลอกแผนของนักกีฬาที่ไม่ได้ดูแลได้ (ยืนยันแล้ว)

**ไฟล์:** `plan_service.py` ฟังก์ชัน `copy_nutrition_plan`, `list_templates`

**อาการ:** นักโภชนาการที่ไม่ได้ดูแล ATH-002 เปิดแผนไม่ได้ (403) แต่สั่ง copy แผนนั้นไปให้คนอื่นได้ (201) จึงอ่านเนื้อหาได้ทางอ้อม และนักกีฬาเรียก `/nutrition-plans/templates` ได้ 200 ซึ่งไม่มีการซ่อน kcal ตาม display mode

**แก้**
1. ใน `copy_nutrition_plan` ถ้า `source.athlete_id is not None` ให้เรียก `verify_athlete_access(session, current_user, source.athlete_id, "meal_plan")` ก่อนอ่านมื้ออาหาร
2. ให้ `/nutrition-plans/templates` ใช้ได้เฉพาะ `SPORTS_DIETITIAN` บทบาทอื่นได้ 403

### A3. Weekly summary เปิดให้แอดมิน (ยืนยันแล้ว)

**ไฟล์:** `apps/api/app/modules/ai_intelligence/weekly_summary.py`, `ai_intelligence/router.py`

**อาการ:** แอดมินได้ 200 ทั้งที่ตารางใน spec กำหนดสิทธิ์ Nutrition Summary ของแอดมินเป็น None

**แก้:** เปลี่ยน scope เป็น `"nutrition_summary"` และเอา `ORG_ADMIN` ออกจาก `require_roles` ของ endpoint นี้

**ฝั่งเว็บ:** `WeeklyAISummaryCard.tsx` ต้องแสดงข้อความเมื่อได้ 403 โดยหน้าไม่พัง

### A4. kcal หลุดผ่าน `ai_raw_output` (ยืนยันแล้ว)

**ไฟล์:** `apps/api/app/modules/nutrition/service.py` ฟังก์ชัน `format_food_log_response`

**อาการ:** นักกีฬาโหมด `ADHERENCE_ONLY` ได้ `total_kcal = null` แต่ `ai_raw_output.matched_items[].kcal` ยังมีตัวเลข

**แก้:** เมื่อ `apply_blind` เป็นจริง ให้ส่งสำเนาของ `ai_raw_output` ที่ `matched_items` ผ่าน `_mask_items` แล้ว
- ห้ามแก้ dict ต้นฉบับใน `log.ai_raw_output` เพราะจะไปเขียนทับข้อมูลใน DB
- รองรับกรณี `ai_raw_output` เป็น `None` หรือไม่มี `matched_items`

### A5. Cross-module overview รั่ว (ยืนยันแล้ว, ทำใน Sprint 4)

**ไฟล์:** `apps/api/app/modules/sports_science/cross_module_service.py`, `apps/web/src/components/athletes/OverviewCrossModule.tsx`

**อาการ**
- โค้ชที่ไม่มี consent และแอดมินเห็น kcal, CHO และ EA รายวัน
- นักกีฬาโหมด `ADHERENCE_ONLY` เห็น kcal

**แก้ฝั่ง API**
1. คง `verify_athlete_access(..., "profile_core")` ไว้เป็นด่านแรก
2. ตรวจเพิ่มว่าเห็นข้อมูลโภชนาการได้ไหม โดยใช้ scope `"nutrition_summary"` ถ้าได้ `HTTPException` สถานะ 403 ให้ถือว่าไม่มีสิทธิ์ ข้อผิดพลาดอื่นให้ raise ต่อ
3. ส่งผลเข้า `build_cross_module_overview` เป็น parameter ที่ต้องระบุเสมอ (ไม่มี default) เพื่อไม่ให้คนเรียกลืม
4. เพิ่ม field `nutrition_visibility` ระดับบนสุดของ response

| กรณี | `nutrition_visibility` | `nutrition_card` | `intake_kcal`, `ea_kcal_per_kg_ffm` | `cho_g` |
|---|---|---|---|---|
| มีสิทธิ์, หรือนักกีฬา `FULL_MACROS` | `FULL` | ค่าเดิม | ค่าเดิม | ค่าเดิม |
| นักกีฬา `PORTION_BLOCKS` | `MASKED` | `avg_intake_kcal = null` | `null` | ค่าเดิม |
| นักกีฬา `ADHERENCE_ONLY` | `MASKED` | `avg_intake_kcal = null` | `null` | `null` |
| ไม่มีสิทธิ์ | `HIDDEN` | `null` | `null` | `null` |

- ต้องคง key ไว้ทุกตัวและใช้ `null` ห้ามใช้ `0` เพราะจะเข้าใจผิดว่าไม่ได้กิน
- กรณี `HIDDEN` ไม่ต้อง query `food_logs` เลย
- `srpe_load`, `eee_kcal`, `sleep_hours`, `gi_distress_flag` คงเดิม

**แก้ฝั่งเว็บ**
- ปรับ type ให้รับ `null`
- `HIDDEN`: การ์ด Nutrition แสดง "ไม่มีสิทธิ์ดูข้อมูลโภชนาการ"
- `MASKED`: แสดงจำนวนมื้อที่บันทึก ไม่แสดง kcal
- ทั้งสองกรณี: ซ่อนแท่ง Intake และแกนซ้ายของกราฟ และปรับหัวข้อกราฟไม่ให้กล่าวถึง Intake

### เทสต์กลุ่ม A

สร้าง `apps/api/tests/test_nutrition_privacy.py` (Sprint 3) แล้วเพิ่มเทสต์ A5 ใน `test_sports_science_modules.py` (Sprint 4)

- ATH-001 มี consent ให้โค้ช, ATH-002 ไม่มี (มาจาก seed)
- ทดสอบทุกช่องของตารางกติกา โดยใช้ `pytest.mark.parametrize` ตามบทบาท
- ตรวจเนื้อหา response ด้วย ไม่ใช่แค่ status: กรณี `HIDDEN` ต้องไม่มีค่า kcal, CHO หรือ EA ใน `timeline` ทุกวัน
- โค้ชกับ ATH-001: เพิกถอน consent แล้วข้อมูลต้องหายทันที จากนั้นคืนค่า consent
- A2: ถอดการดูแลของนักโภชนาการออกจากนักกีฬาชั่วคราว แล้ว copy ต้องได้ 403 (ต้องล้างทั้ง care assignment และ `primary_dietitian_id`)
- A4: หลังอ่าน response แบบซ่อนแล้ว ค่า `ai_raw_output` ใน DB ต้องเหมือนเดิมทุกตัว
- ทุกเทสต์ต้องคืนค่า seed ใน `finally`

## 5. กลุ่ม B: AI เขียนทับผลที่รับรองแล้ว (ยืนยันแล้ว)

**ไฟล์:** `apps/api/app/modules/ai_intelligence/food_recognition.py`

**อาการ:** หลังนักโภชนาการ verify แล้ว (`FEEDBACK_SENT`, 136 kcal) นักกีฬายังเรียกได้ทั้งสอง endpoint
- `POST /ai/food-logs/{id}/clarify` ได้ 200: `is_clinically_verified` กลายเป็น `false`, kcal เป็น 234.6, สถานะถอยเป็น `DIETITIAN_REVIEW`
- `POST /ai/food-logs/{id}/analyze` ได้ 200: `ai_raw_output` ถูกเขียนใหม่ และสถานะเป็น `NEEDS_CLARIFICATION`

**สาเหตุ:** ทั้งสองทางไม่ได้ใช้ state machine และตั้ง `is_clinically_verified = False` ทุกครั้ง

### ผลที่ต้องได้

| สถานะปัจจุบัน | `analyze` | `clarify` |
|---|---|---|
| `SUBMITTED` และยังไม่มี `ai_raw_output` | ทำได้ | 409 |
| `SUBMITTED` และมี `ai_raw_output` แล้ว | 409 | 409 |
| `AI_PROCESSED`, `NEEDS_CLARIFICATION` | 409 | ทำได้ |
| `DIETITIAN_REVIEW`, `FEEDBACK_SENT`, `ATHLETE_ACKNOWLEDGED`, `DRAFT` | 409 | 409 |

เมื่อได้ 409 ต้องไม่มี field ใดของ log เปลี่ยน

### วิธีแก้

1. ใช้ `assert_transition_allowed` จาก `nutrition/state_machine.py` ห้ามแก้ `ALLOWED_TRANSITIONS`
   - `analyze` เดินสองขั้น: `SUBMITTED -> AI_PROCESSED` แล้วค่อย `AI_PROCESSED -> NEEDS_CLARIFICATION` ถ้ามีคำถาม
   - `clarify` ต้องเช็กเพิ่มว่าสถานะเป็น `AI_PROCESSED` หรือ `NEEDS_CLARIFICATION` เพราะ state machine ยอมให้ `SUBMITTED -> DIETITIAN_REVIEW` ด้วย
2. เอาบรรทัด `log.is_clinically_verified = False` ออก แล้วปฏิเสธด้วย 409 ถ้าค่าเป็น `True` อยู่แล้ว AI ต้องไม่แตะ field นี้
3. กันสองคำสั่งชนกัน (เช่น verify ระหว่างรอ AI ตอบ)
   - `clarify`: โหลดแถวแบบล็อกด้วย `with_for_update` แล้วค่อยเช็กสถานะ
   - `analyze`: เช็กสถานะก่อนเรียก VLM แล้วหลัง VLM ตอบ ให้โหลดแถวใหม่แบบล็อก (`populate_existing=True`) และเช็กซ้ำก่อนเขียน อย่าถือล็อกระหว่างรอ VLM เพราะอาจนานถึง 20 วินาที
   - `verify_food_log` และ `confirm_food_log` ใน `nutrition/service.py`: โหลดแบบล็อกเช่นกัน
4. เคารพ consent เรื่อง AI (อ่านโค้ด: ระบบเก็บ `allow_ai_food_processing` แต่ไม่มีที่ไหนตรวจ)
   - ก่อนเรียก VLM ให้ใช้ `get_active_consent` ถ้าไม่มี consent หรือค่าเป็น `False` ให้ตอบ 403
   - seed ให้ค่านี้เป็น `True` ทุกคน เทสต์เดิมจึงไม่ควรกระทบ

### เทสต์กลุ่ม B

เพิ่มใน `apps/api/tests/test_ai_pipeline.py`

1. ลำดับปกติ `analyze -> clarify -> verify` ยังผ่าน
2. หลัง verify: `clarify` และ `analyze` ได้ 409 และค่าใน DB ของ `is_clinically_verified`, `verified_items`, `athlete_confirmed_items`, `ai_raw_output`, `total_kcal`, `workflow_status`, `reviewed_by` เหมือนเดิม
3. หลัง `ATHLETE_ACKNOWLEDGED` ได้ผลเหมือนข้อ 2
4. `analyze` ครั้งที่สองได้ 409 และ `ai_raw_output` ไม่เปลี่ยน
5. `clarify` ขณะ `SUBMITTED` ได้ 409
6. ใช้ VLM adapter จำลองที่เปลี่ยนสถานะ log เป็นรับรองแล้วระหว่าง `decompose_meal` แล้ว `analyze` ต้องได้ 409 โดยไม่ทับผล
7. `allow_ai_food_processing = False` แล้ว `analyze` ได้ 403 และ adapter ไม่ถูกเรียก

## 6. กลุ่ม C: Webhook Sports Scout (ยืนยันแล้ว)

**ไฟล์:** `apps/api/app/modules/integrations/sports_scout_router.py`

### C1. EA ใช้ EEE แค่ session ล่าสุด

**อาการ:** ส่ง session 640 kcal แล้วตามด้วย 500 kcal ในวันเดียวกัน ระบบใช้แค่ 500 ค่า EA จึงสูงเกินจริงและอาจไม่เตือน RED

**แก้:** หลัง `session.flush()` ให้รวม `estimated_eee_kcal` ของทุก `TrainingSession` ของนักกีฬาในวันนั้น (ทุกแหล่ง รวม `MANUAL`) ด้วย `func.coalesce(func.sum(...), 0)` แล้วใช้ยอดนี้คำนวณ EA ซึ่งตรงกับวิธีของ `cross_module_service.py`
- เกณฑ์ AMBER `estimated_eee_kcal > planned + 300` ยังเทียบราย session ตาม spec
- เพิ่ม `day_total_eee_kcal` ใน response ส่วน `estimated_eee_kcal` เดิมให้คงความหมายเดิม

### C2. ส่งซ้ำแล้วแจ้งเตือนซ้ำ

**อาการ:** ส่ง payload เดิมสองครั้ง ได้ `CREATED` แล้ว `UPDATED` แต่ `alert_created` เป็น `true` ทั้งสองครั้ง

**แก้:** ก่อนสร้าง ให้หา `Notification` เดิมที่ `organization_id`, `category = SPORTS_SCOUT_HIGH_LOAD`, `linked_entity_type = TRAINING_SESSION`, `linked_entity_id = ts.id` ตรงกัน
- ไม่มีของเดิม: สร้างใหม่และส่ง WebSocket
- มีระดับเท่ากันหรือสูงกว่าอยู่แล้ว (รวมที่อ่านแล้ว): ไม่สร้าง ไม่ส่ง และ `alert_created = false`
- เดิมเป็น AMBER แล้วตอนนี้เป็น RED: สร้าง RED ใหม่หนึ่งรายการ

### C3. บันทึกผิดวัน

**อาการ:** `2026-12-23T18:30:00Z` คือ 01:30 น. ของวันที่ 24 เวลาไทย แต่ระบบบันทึกเป็นวันที่ 23

**แก้**
- หลังตั้ง tenant context ให้แปลงเวลาตาม `organizations.timezone` โดยใช้ `get_org_timezone` จาก `gamification/engine.py` ห้ามเขียน `Asia/Bangkok` ตายตัว
- เปลี่ยน type ของ `started_at` เป็น `pydantic.AwareDatetime` เวลาที่ไม่มี offset จะได้ 422 (contract ตัวอย่างมี offset อยู่แล้ว)

### C4. ส่งพร้อมกันอาจได้ 500 (อ่านโค้ด)

**สาเหตุ:** โค้ดใช้วิธีค้นหาก่อนแล้วค่อยเพิ่ม ถ้าสองคำสั่งที่ `external_session_id` เดียวกันมาพร้อมกัน ตัวที่สองจะชน unique index

**แก้:** ขอ `pg_advisory_xact_lock` ที่ต้น transaction หลังตั้ง tenant context โดยใช้ bind parameter

```python
await session.execute(
    text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
    {"k": f"sports-scout:{org_id}:{payload.external_session_id}"},
)
```

### เทสต์กลุ่ม C

เพิ่มใน `apps/api/tests/test_sports_scout_integration.py` ใช้ ATH-001 (`ffm_kg = 61.6`) และวันที่ที่ไม่มีข้อมูลอื่น เช่น 2026-11-15 โดยใส่ `FoodLog` รวม 3000 kcal

| ขั้น | ส่ง | ผลที่ต้องได้ |
|---|---|---|
| 1 | session A, EEE 640 | EA = 38.31, แจ้งเตือน AMBER, `alert_created = true` |
| 2 | session A ซ้ำ | `UPDATED`, `alert_created = false`, มี notification 1 รายการ |
| 3 | session B วันเดียวกัน, EEE 600 | `day_total_eee_kcal = 1240`, EA = 28.57, แจ้งเตือน RED |
| 4 | session A ซ้ำอีกครั้ง | A ขยับจาก AMBER เป็น RED หนึ่งครั้ง |
| 5 | session A ซ้ำอีกครั้ง | ไม่มีแจ้งเตือนเพิ่ม |

เทสต์อื่น
- `2026-11-15T18:30:00Z` ต้องได้ `session_date = 2026-11-16`
- `2026-11-15T14:00:00+07:00` ต้องได้ `2026-11-15`
- เวลาไม่มี offset ได้ 422
- ส่ง payload เดียวกันพร้อมกันสองคำสั่งด้วย `asyncio.gather` ต้องได้ 200 ทั้งคู่ มี session เดียว และมีแจ้งเตือนไม่เกินหนึ่ง

## 7. ตรวจงานและรายงาน

### ก่อน push ทุก branch

รันตามขั้นตอนใน `.github/workflows/ci.yml` กับ DB ใหม่ที่ว่าง และใช้ role `sportscience_app` แบบ `NOBYPASSRLS`

- [ ] `alembic upgrade head`
- [ ] `python scripts/seed.py` สองรอบ
- [ ] `pytest -v` ผ่านทั้งหมด รวมเทสต์เดิม
- [ ] รัน `pytest` ซ้ำอีกรอบบน DB เดิมแล้วยังผ่าน (พิสูจน์ว่าเทสต์คืนค่าข้อมูลครบ)
- [ ] `python scripts/export_openapi.py` แล้ว commit `packages/contracts/openapi.json` ถ้าเปลี่ยน
- [ ] ใน `apps/web`: `npm ci`, `npx tsc --noEmit`, `npm run build`
- [ ] `git diff` ไม่มีไฟล์นอกขอบเขต และไม่มีความลับ

### หลัง push

- [ ] CI ของ PR #11 และ #12 รันจริงและเขียวทั้งสอง job

### รายงานที่ต้องส่ง

1. ตาราง: ข้อ (CI, A1–A5, B, C1–C4) / commit / เทสต์ที่ครอบคลุม / ผล
2. ผลเทสต์ใหม่ **ก่อนแก้** (ต้องไม่ผ่าน) และ **หลังแก้** (ต้องผ่าน)
3. จำนวนเทสต์รวมของแต่ละ branch และลิงก์ CI
4. จุดที่ทำต่างจากแผน พร้อมเหตุผล
5. สิ่งที่ไม่ได้ทำหรือไม่ได้ทดสอบ ให้เขียนตรงๆ

### ให้หยุดแล้วถามเมื่อ

- ต้องเปลี่ยน schema, state machine หรือตาราง RBAC
- เทสต์เดิมไม่ผ่านเพราะพฤติกรรมใหม่ขัดกับที่เทสต์คาดไว้
- branch มี commit ใหม่ที่ทับไฟล์เดียวกัน

## 8. เรื่องที่พบแต่ไม่ทำในรอบนี้

ทั้งหมดมาจากการอ่านโค้ด ควรเปิด issue แยก

1. AI อ่านรูปยังใช้จริงไม่ได้: หน้าเว็บไม่เรียก `/analyze` หรือ `/clarify` และ adapter ของ Gemini กับ OpenAI ส่งแค่ลิงก์รูปเป็นข้อความ
2. ไม่มีตัวตั้งเวลาเรียก rollover ของ streak (Sprint 2.5)
3. หลายไฟล์ใช้ `date.today()` ตามเวลาเครื่อง server ถ้า server เป็น UTC ช่วง 00:00–06:59 น. เวลาไทยจะลงเป็นวันก่อนหน้า
4. `clarify` พา log ไป `DIETITIAN_REVIEW` โดยไม่เรียก `record_activity` มื้อนั้นจึงไม่นับ streak
5. EA คิดจากอาหารที่บันทึก ณ เวลานั้น ถ้าวันยังไม่จบอาจเตือน RED เร็วเกินไป ต้องให้นักโภชนาการกำหนดกติกา
6. ถ้าบันทึก session เองและ Sports Scout ส่ง session เดียวกันมาด้วย EEE จะถูกนับสองครั้ง
7. ยังไม่มี endpoint แผนอาหารแบบสรุปสำหรับโค้ชและ staff ตาม spec
