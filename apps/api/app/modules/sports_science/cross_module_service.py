"""Multi-dimensional Cross-Module Sports Science Overview.

Combines Nutrition EA/Intake + Training sRPE/EEE + Recovery/GI + Performance
WITHOUT collapsing them into a single opaque score.
"""

from datetime import date, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, verify_athlete_access
from app.models import (
    AthleteAnthropometry,
    FoodLog,
    PerformanceTest,
    RecoveryLog,
    TrainingSession,
)
from app.modules.nutrition.calc_engine import calculate_energy_availability
from app.modules.sports_science.training_router import compute_acwr

router = APIRouter(prefix="/api/v1", tags=["Sports Science — Cross-Module"])


async def build_cross_module_overview(
    session: AsyncSession,
    athlete_id: UUID,
    *,
    can_view_nutrition: bool,
    nutrition_display_mode: str = "FULL_MACROS",
    days: int = 14,
) -> dict[str, Any]:
    end_day = date.today()
    start_day = end_day - timedelta(days=days - 1)
    start_28 = end_day - timedelta(days=27)

    if not can_view_nutrition:
        nutrition_visibility = "HIDDEN"
    elif nutrition_display_mode in {"PORTION_BLOCKS", "ADHERENCE_ONLY"}:
        nutrition_visibility = "MASKED"
    else:
        nutrition_visibility = "FULL"

    ffm_kg: float | None = None
    foods: list[FoodLog] = []
    if nutrition_visibility != "HIDDEN":
        anthro = (
            await session.execute(
                select(AthleteAnthropometry)
                .where(AthleteAnthropometry.athlete_id == athlete_id)
                .order_by(desc(AthleteAnthropometry.measured_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        ffm_kg = float(anthro.ffm_kg) if anthro and anthro.ffm_kg else None

        foods = list(
            (
                await session.execute(
                    select(FoodLog).where(
                        FoodLog.athlete_id == athlete_id,
                        FoodLog.log_date >= start_day,
                        FoodLog.log_date <= end_day,
                    )
                )
            )
            .scalars()
            .all()
        )

    sessions = list(
        (
            await session.execute(
                select(TrainingSession).where(
                    TrainingSession.athlete_id == athlete_id,
                    TrainingSession.session_date >= start_28,
                    TrainingSession.session_date <= end_day,
                )
            )
        )
        .scalars()
        .all()
    )
    recoveries = list(
        (
            await session.execute(
                select(RecoveryLog).where(
                    RecoveryLog.athlete_id == athlete_id,
                    RecoveryLog.log_date >= start_day,
                    RecoveryLog.log_date <= end_day,
                )
            )
        )
        .scalars()
        .all()
    )
    tests = list(
        (
            await session.execute(
                select(PerformanceTest)
                .where(PerformanceTest.athlete_id == athlete_id)
                .order_by(desc(PerformanceTest.test_date))
                .limit(5)
            )
        )
        .scalars()
        .all()
    )

    intake_by_day: dict[date, float] = {}
    cho_by_day: dict[date, float] = {}
    if nutrition_visibility != "HIDDEN":
        for f in foods:
            intake_by_day[f.log_date] = intake_by_day.get(f.log_date, 0.0) + float(
                f.total_kcal or 0
            )
            cho_by_day[f.log_date] = cho_by_day.get(f.log_date, 0.0) + float(
                f.total_cho_g or 0
            )

    srpe_by_day: dict[date, int] = {}
    eee_by_day: dict[date, float] = {}
    for s in sessions:
        if s.session_date >= start_day:
            srpe_by_day[s.session_date] = srpe_by_day.get(s.session_date, 0) + int(
                s.srpe_load or 0
            )
            eee_by_day[s.session_date] = eee_by_day.get(s.session_date, 0.0) + float(
                s.estimated_eee_kcal or 0
            )

    rec_by_day = {r.log_date: r for r in recoveries}
    timeline: list[dict[str, Any]] = []
    for i in range(days):
        d = start_day + timedelta(days=i)
        eee = round(eee_by_day.get(d, 0.0), 1)
        rec = rec_by_day.get(d)

        if nutrition_visibility == "HIDDEN":
            intake_val: float | None = None
            cho_val: float | None = None
            ea_val: float | None = None
        elif nutrition_visibility == "MASKED":
            intake_val = None
            ea_val = None
            cho_val = (
                None
                if nutrition_display_mode == "ADHERENCE_ONLY"
                else round(cho_by_day.get(d, 0.0), 1)
            )
        else:
            intake = round(intake_by_day.get(d, 0.0), 1)
            intake_val = intake
            cho_val = round(cho_by_day.get(d, 0.0), 1)
            ea_val = (
                calculate_energy_availability(intake, eee, ffm_kg)["ea_kcal_per_kg_ffm"]
                if (ffm_kg and intake > 0)
                else None
            )

        timeline.append(
            {
                "date": d.isoformat(),
                "label": d.strftime("%d/%m"),
                "intake_kcal": intake_val,
                "cho_g": cho_val,
                "srpe_load": srpe_by_day.get(d, 0),
                "eee_kcal": eee,
                "ea_kcal_per_kg_ffm": ea_val,
                "sleep_hours": float(rec.sleep_hours) if rec and rec.sleep_hours else None,
                "gi_distress_flag": bool(rec.gi_distress_flag) if rec else False,
            }
        )

    acwr_info = compute_acwr(sessions, as_of=end_day)
    avg_sleep = (
        round(
            sum(float(r.sleep_hours) for r in recoveries if r.sleep_hours is not None)
            / max(1, sum(1 for r in recoveries if r.sleep_hours is not None)),
            1,
        )
        if any(r.sleep_hours is not None for r in recoveries)
        else None
    )
    gi_count = sum(1 for r in recoveries if r.gi_distress_flag)

    if nutrition_visibility == "HIDDEN":
        nutrition_card: dict[str, Any] | None = None
    elif nutrition_visibility == "MASKED":
        nutrition_card = {
            "avg_intake_kcal": None,
            "ffm_kg": ffm_kg,
            "logged_meals_count": len(foods),
        }
    else:
        avg_intake = (
            round(sum(intake_by_day.values()) / len(intake_by_day), 0)
            if intake_by_day
            else 0.0
        )
        nutrition_card = {
            "avg_intake_kcal": avg_intake,
            "ffm_kg": ffm_kg,
            "logged_meals_count": len(foods),
        }

    return {
        "athlete_id": str(athlete_id),
        "days": days,
        "nutrition_visibility": nutrition_visibility,
        "nutrition_card": nutrition_card,
        "training_card": acwr_info,
        "recovery_card": {
            "avg_sleep_hours": avg_sleep,
            "gi_distress_events": gi_count,
            "checkins_count": len(recoveries),
        },
        "performance_card": {
            "latest_tests": [
                {
                    "id": str(t.id),
                    "test_type": t.test_type,
                    "value": float(t.value),
                    "unit": t.unit,
                    "test_date": t.test_date.isoformat(),
                }
                for t in tests
            ]
        },
        "timeline": timeline,
    }


@router.get("/athletes/{athlete_id}/cross-module-overview")
async def get_cross_module_overview(
    athlete_id: UUID,
    days: int = Query(default=14, ge=7, le=28),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> dict[str, Any]:
    athlete = await verify_athlete_access(session, current_user, athlete_id, "profile_core")
    can_view_nutrition = True
    try:
        await verify_athlete_access(session, current_user, athlete_id, "nutrition_summary")
    except HTTPException as exc:
        if exc.status_code == status.HTTP_403_FORBIDDEN:
            can_view_nutrition = False
        else:
            raise

    display_mode = (
        athlete.nutrition_display_mode if current_user.role == "ATHLETE" else "FULL_MACROS"
    )
    return await build_cross_module_overview(
        session,
        athlete_id,
        can_view_nutrition=can_view_nutrition,
        nutrition_display_mode=display_mode,
        days=days,
    )
