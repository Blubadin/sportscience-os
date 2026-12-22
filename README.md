# SPORTSCIENCE OS

> **One Athlete. One Data Ecosystem.**  
> แพลตฟอร์มวิทยาศาสตร์การกีฬาและโภชนาการกีฬาแบบโมดูลาร์ (Modular Sports Science & Athlete Nutrition Intelligence Platform)

> **หมายเหตุข้อมูลจำลอง (Synthetic Demo Data):** ชื่อองค์กรตัวอย่าง (`Kasem Sports Science Center`, `Test Isolation Club`), ข้อมูลนักกีฬา, ประวัติอาหาร และบัญชีทดสอบในโปรเจกต์นี้เป็น **ข้อมูลจำลองทั้งหมด** เพื่อการพัฒนาและทดสอบระบบเท่านั้น ไม่มีการเก็บข้อมูลสุขภาพส่วนบุคคลจริงในรีโปนี้

## สถาปัตยกรรมและเทคโนโลยีหลัก

| Layer | Technology |
| --- | --- |
| **Web Dashboard + Athlete PWA** | Next.js 15 (App Router, TypeScript strict), Tailwind CSS, shadcn/ui, Lucide, Recharts (`npm`) |
| **Backend API (Modular Monolith)** | Python 3.12, FastAPI, SQLAlchemy 2.0 (async + `asyncpg`), Alembic, Pydantic v2, JWT + bcrypt |
| **Database & Storage** | PostgreSQL 16 (`pg_trgm` + Multi-Tenant `FORCE ROW LEVEL SECURITY`), Redis 7, MinIO S3 |
| **Async & Real-Time** | FastAPI `BackgroundTasks` + Redis Pub/Sub backing WebSocket Manager |
| **AI Pipeline** | 2-Stage Hybrid VLM + Deterministic DB Lookup (Gemini API primary + `MockVLMAdapter` for CI/Tests) |
| **Shared Contracts** | `packages/contracts/` (Exported OpenAPI JSON + TypeScript types) |
| **Language** | UI ภาษาไทยเป็นหลัก (คงศัพท์เทคนิคอังกฤษ เช่น `RMR`, `EA`, `sRPE`, `ACWR`) / โค้ดและ API เป็นอังกฤษ |

## 7 โมดูลหลัก (ใช้ `athlete_id` / `athlete_code` เดียวกัน)

1. **Nutrition (V1 Core)** — บันทึกอาหาร (Photo/Text/Voice/DB), 2-Stage AI, Dietitian Split-View Review, Meal Plan Builder, Hydration/Sweat Rate, Fueling Flame Streak
2. **Training** — ตารางฝึก, Foster sRPE load, ACWR, Estimated EEE
3. **Performance** — ผลทดสอบสมรรถภาพมาตรฐาน (Handgrip, Sit-and-Reach, Reaction Time, CMJ, Sprint, Agility)
4. **Recovery** — การนอนหลับ, ความล้า, ความเมื่อยล้ากล้ามเนื้อ, อารมณ์, GI Distress flag
5. **Video Analysis** — เชื่อมต่อระบบวิเคราะห์วิดีโอภายนอก (เช่น Sports Scout v2)
6. **Assessment** — ประวัติสัดส่วนร่างกาย (InBody/Tanita/DXA/Skinfold) และรายงาน
7. **AI Intelligence** — วิเคราะห์ภาพอาหาร + คำถามเสริมไม่เกิน 2 ข้อ, Weekly Summary แบบมี Citation

## แผนการพัฒนา (Sprint Roadmap)

ดูรายละเอียดสเปกฉบับเต็มได้ใน [`CLAUDE.md`](CLAUDE.md) และโฟลเดอร์ [`docs/`](docs/):

- **Sprint 0**: Monorepo Foundation, Docker, PostgreSQL Schema (RLS), Thai Food Seed (60+ รายการ), Next.js 15 Shell
- **Sprint 1**: IAM, RBAC Privacy Wall, PDPA Consent, Dietitian Dashboard, 7-Tab Athlete Profile
- **Sprint 2**: Nutrition Core Loop (Athlete Mobile PWA, Split-View Review, Real-Time Chat)
- **Sprint 2.5**: Fueling Flame Gamification, Timezone Streak Engine & Fuelly Mascot UI
- **Sprint 3**: Sports Nutrition Calc Engine, 2-Stage AI Food Recognition, Meal Plan Builder, AI Weekly Summary
- **Sprint 4**: Cross-Module Sports Science (Training/Performance/Recovery) & Sports Scout v2 Webhook Integration

## โครงสร้างรีโป

```text
sportscience-os/
├── CLAUDE.md
├── START_HERE_PROMPT.md
├── README.md
├── .github/workflows/ci.yml
├── docker-compose.yml            # (Sprint 0)
├── apps/
│   ├── api/                      # FastAPI + SQLAlchemy 2.0 + Alembic + Pytest
│   └── web/                      # Next.js 15 + Tailwind + Athlete PWA
├── packages/
│   └── contracts/                # OpenAPI schema & TypeScript types
└── docs/
    ├── 01_PRODUCT_AND_NUTRITION_SPEC.md
    ├── 02_DATABASE_AND_API_SPEC.md
    ├── 03_AI_PIPELINE_AND_GAMIFICATION_SPEC.md
    └── sprints/
        ├── SPRINT_0_FOUNDATION.md
        ├── SPRINT_1_IAM_DASHBOARD.md
        ├── SPRINT_2_NUTRITION_LOOP.md
        ├── SPRINT_2_5_FUELING_FLAME.md
        ├── SPRINT_3_AI_MEAL_PLAN.md
        └── SPRINT_4_SPORTS_SCIENCE_SCOUT.md
```

## License

All Rights Reserved. (ยังไม่ได้ระบุ Open-Source License)
