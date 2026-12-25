"""AI Weekly Athlete Summary Generator with strict provenance & clinical guardrails.

Rule 1 (Data Provenance): Every bullet cites concrete record counts/IDs.
Rule 2 (Verified vs Unverified Flag): Clearly distinguishes Dietitian-verified vs AI-estimated.
Rule 3 (No Autonomous Prescription): Ends with Suggested Review; never alters plans.
"""

from datetime import date, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, verify_athlete_access
from app.models import FoodLog, HydrationLog, TrainingSession


async def generate_weekly_summary(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    *,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "nutrition_summary"
    )
    end_day = as_of_date or date.today()
    start_day = end_day - timedelta(days=6)

    food_logs = list(
        (
            await session.execute(
                select(FoodLog).where(
                    FoodLog.athlete_id == athlete.id,
                    FoodLog.log_date >= start_day,
                    FoodLog.log_date <= end_day,
                )
            )
        )
        .scalars()
        .all()
    )
    hydration_logs = list(
        (
            await session.execute(
                select(HydrationLog).where(
                    HydrationLog.athlete_id == athlete.id,
                    HydrationLog.log_date >= start_day,
                    HydrationLog.log_date <= end_day,
                )
            )
        )
        .scalars()
        .all()
    )
    training_sessions = list(
        (
            await session.execute(
                select(TrainingSession).where(
                    TrainingSession.athlete_id == athlete.id,
                    TrainingSession.session_date >= start_day,
                    TrainingSession.session_date <= end_day,
                )
            )
        )
        .scalars()
        .all()
    )

    verified_count = sum(1 for l in food_logs if l.is_clinically_verified)
    unverified_count = len(food_logs) - verified_count
    dehyd_alerts = [
        h for h in hydration_logs if h.dehydration_pct is not None and float(h.dehydration_pct) > 2.0
    ]
    total_fluid_ml = sum(h.fluid_ml for h in hydration_logs)
    total_srpe = sum(int(t.srpe_load or 0) for t in training_sessions)
    total_eee = round(sum(float(t.estimated_eee_kcal or 0) for t in training_sessions), 1)

    bullets = [
        {
            "text": (
                f"บันทึกอาหารทั้งหมด {len(food_logs)} มื้อในช่วง 7 วัน "
                f"(รับรองโดยนักโภชนาการแล้ว {verified_count} มื้อ · AI/รอยืนยัน {unverified_count} มื้อ)"
            ),
            "verified": unverified_count == 0 and verified_count > 0,
            "citations": [str(l.id) for l in food_logs[:10]],
        },
        {
            "text": (
                f"บันทึกน้ำดื่ม {len(hydration_logs)} ครั้ง รวม {total_fluid_ml} ml "
                f"(พบภาวะขาดน้ำ >2%: {len(dehyd_alerts)} ครั้ง)"
            ),
            "verified": True,
            "citations": [str(h.id) for h in hydration_logs[:10]],
        },
        {
            "text": (
                f"ฝึกซ้อม {len(training_sessions)} sessions · Foster sRPE รวม {total_srpe} "
                f"· ประมาณการ EEE รวม {total_eee} kcal"
            ),
            "verified": True,
            "citations": [str(t.id) for t in training_sessions[:10]],
        },
    ]

    return {
        "athlete_id": str(athlete.id),
        "athlete_code": athlete.athlete_code,
        "period_start": start_day.isoformat(),
        "period_end": end_day.isoformat(),
        "verified_food_logs": verified_count,
        "unverified_ai_food_logs": unverified_count,
        "has_unverified_entries": unverified_count > 0,
        "bullets": bullets,
        "suggested_review": (
            "Suggested Review: กรุณาตรวจสอบรายการอาหารที่ยังเป็น AI Estimated "
            "ควบคู่กับภาระการฝึก (sRPE/EEE) และการชดเชยน้ำก่อนพิจารณาปรับแผนโดยนักโภชนาการกีฬา"
        ),
        "autonomous_prescription": False,
    }
