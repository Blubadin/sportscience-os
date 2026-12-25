# SPORTSCIENCE OS

> **One Athlete. One Data Ecosystem.**  
> แพลตฟอร์มวิทยาศาสตร์การกีฬาและโภชนาการกีฬาแบบโมดูลาร์ (Modular Sports Science & Athlete Nutrition Intelligence Platform)

> **หมายเหตุข้อมูลจำลอง (Synthetic Demo Data):** ชื่อองค์กรตัวอย่าง (`Kasem Sports Science Center`, `Test Isolation Club`), ข้อมูลนักกีฬา, ประวัติอาหาร และรหัสผ่านทดสอบในโปรเจกต์นี้เป็น **ข้อมูลจำลองทั้งหมด** เพื่อการพัฒนาและทดสอบระบบเท่านั้น ไม่มีการเก็บข้อมูลสุขภาพส่วนบุคคลจริงในรีโปนี้

## สถาปัตยกรรมและเทคโนโลยีหลัก

| Layer | Technology |
| --- | --- |
| **Web Dashboard + Athlete PWA** | Next.js 15 (App Router, TypeScript strict), Tailwind CSS, Lucide, Recharts (`npm`) + Same-Origin API Proxy |
| **Backend API (Modular Monolith)** | Python 3.12, FastAPI, SQLAlchemy 2.0 (async + `asyncpg`), Alembic, Pydantic v2, JWT + bcrypt |
| **Database & Storage** | PostgreSQL 16 (`pg_trgm` + Multi-Tenant `FORCE ROW LEVEL SECURITY`), Redis 7, MinIO S3 |
| **Async & Real-Time** | FastAPI `BackgroundTasks` + Redis Pub/Sub backing WebSocket Manager |
| **AI Pipeline** | 2-Stage Hybrid VLM + Deterministic DB Lookup (Gemini API, `MockVLMAdapter` for CI/Tests; ปิดเป็นค่าเริ่มต้นด้วย `AI_PHOTO_ENABLED`) |
| **Shared Contracts** | `packages/contracts/openapi.json` (Exported from FastAPI) |
| **Language** | UI ภาษาไทยเป็นหลัก (คงศัพท์เทคนิคอังกฤษ เช่น `RMR`, `EA`, `sRPE`, `ACWR`) / โค้ดและ API เป็นอังกฤษ |

## สถานะการพัฒนา (ครบทุก Sprint 0 → 4)

- ✅ **Sprint 0**: Monorepo Foundation, Docker Compose, PostgreSQL 16 Schema (21 ตาราง + `FORCE RLS`), 65 Thai & WADA Food Seed, Next.js 15 Shell
- ✅ **Sprint 1**: IAM (JWT + Refresh), 3-Layer RBAC Privacy Wall, PDPA Section 26 Consent, Dietitian Dashboard (`/overview`), Unified 7-Tab Athlete Profile (`/athletes/[id]`)
- ✅ **Sprint 2**: Nutrition Core Loop — Athlete Mobile PWA (`/m/*`), `FastFoodLogger` (Photo/Text/Voice/DB), 3-Pane Split-View Review (`/nutrition/review`), Hydration/Sweat Rate, Real-Time WebSocket Chat (`/messages`)
- ✅ **Sprint 2.5**: Fueling Flame Streak Engine (`Asia/Bangkok`), Freeze Shields, Pause Mode, Clinical Opt-Out, Rate-Limited Nudge (`429`), **Fuelly SVG Mascot**, Next.js API Rewrite Proxy & UI Polish
- ✅ **Sprint 3**: Sports Nutrition Calc Engine (Cunningham/Mifflin RMR, EA/RED-S, 7 Periodized Day-Types, Protein Pacing, Auto-Rescale Copy Plan), Immutable Versioned Nutrition Plans, Meal Plan Builder (`/nutrition/plans/builder`), 2-Stage Hybrid AI Pipeline & Weekly Summary with Citations
- ✅ **Sprint 4**: Cross-Module Sports Science (`Training` sRPE/ACWR, `Performance`, `Recovery`/GI Distress, 4-Axis `OverviewCrossModule`) & **Sports Scout v2 Webhook** (`POST /api/v1/integrations/sports-scout/sessions` + SHA-256 API Key Manager at `/settings/integrations`)

## วิธีรันระบบในเครื่อง (Local Startup)

```bash
# 1. Start PostgreSQL 16 (pg_trgm + NOBYPASSRLS role), Redis 7, MinIO S3
cp .env.example .env
docker compose up -d

# 2. Setup Backend API (Python 3.12)
cd apps/api
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
python scripts/seed.py
python scripts/export_openapi.py
pytest -v
uvicorn app.main:app --reload --port 8000

# 3. Setup Frontend Web + Athlete PWA (Node 22)
cd ../web
npm install
npm run dev
```

เปิดใช้งานได้ที่ `http://localhost:3000` (Next.js จะ proxy `/api/health` และ `/api/v1/*` ไปยัง FastAPI `:8000` อัตโนมัติ)

## บัญชีจำลองสำหรับทดสอบ (Synthetic Demo Accounts)

รหัสผ่านเดียวกันทุกบัญชี: **`DemoPass!2026`**

| Role | Email | Landing Route |
| --- | --- | --- |
| `ORG_ADMIN` | `admin@kasem-demo.local` | `/overview` |
| `SPORTS_DIETITIAN` | `dietitian@kasem-demo.local` | `/overview` |
| `SC_COACH` | `coach@kasem-demo.local` | `/athletes` |
| `SPORTS_SCIENCE_STAFF` | `staff@kasem-demo.local` | `/overview` |
| `ATHLETE` | `athlete1@kasem-demo.local` | `/m/home` |
| `ORG_ADMIN` (Org B Isolation Test) | `admin@isolation-demo.local` | `/overview` |

## Sports Scout v2 Webhook Example

```bash
curl -X POST http://localhost:8000/api/v1/integrations/sports-scout/sessions \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <your_org_api_key>" \
  -d '{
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
  }'
```

## License

All Rights Reserved. (ยังไม่ได้ระบุ Open-Source License)
