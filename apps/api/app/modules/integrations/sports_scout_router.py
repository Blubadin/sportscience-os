from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import desc, func, select, text

from app.core.database import AppAsyncSessionLocal, set_tenant_context
from app.models import (
    AthleteAnthropometry,
    AthleteProfile,
    FoodLog,
    IntegrationApiKey,
    Notification,
    TrainingSession,
)
from app.modules.communication.ws_manager import ws_manager
from app.modules.gamification.engine import get_org_timezone
from app.modules.integrations.api_keys import verify_integration_api_key
from app.modules.nutrition.calc_engine import calculate_energy_availability

router = APIRouter(prefix="/api/v1/integrations", tags=["Integrations — Sports Scout v2"])

DEFAULT_PLANNED_EEE_KCAL = 300.0
SEVERITY_RANK = {"INFO": 0, "AMBER": 1, "RED": 2}


class IntensitySummary(BaseModel):
    total_rallies: int | None = None
    active_play_min: float | None = None
    high_intensity_bouts: int | None = None
    estimated_eee_kcal: float = Field(..., ge=0)


class SportsScoutSessionPayload(BaseModel):
    """Exact Sports Scout v2 Webhook Integration Contract."""

    external_session_id: str = Field(..., min_length=2, max_length=200)
    athlete_code: str = Field(..., min_length=2, max_length=64)
    sport: str
    session_type: str
    started_at: AwareDatetime
    duration_min: int = Field(..., gt=0, le=600)
    rpe_score: int = Field(default=8, ge=1, le=10)
    intensity_summary: IntensitySummary
    video_analysis_url: str | None = None
    key_tags: list[str] = Field(default_factory=list)
    planned_eee_kcal: float | None = None


@router.post("/sports-scout/sessions")
async def ingest_sports_scout_session(
    payload: SportsScoutSessionPayload,
    api_key: IntegrationApiKey = Depends(verify_integration_api_key),
) -> dict[str, Any]:
    org_id = api_key.organization_id
    eee_kcal = float(payload.intensity_summary.estimated_eee_kcal)
    planned_eee = (
        payload.planned_eee_kcal
        if payload.planned_eee_kcal is not None
        else DEFAULT_PLANNED_EEE_KCAL
    )

    async with AppAsyncSessionLocal() as session:
        async with session.begin():
            await set_tenant_context(session, org_id)

            # C4: serialize concurrent webhooks for the same (org_id, external_session_id)
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": f"sports-scout:{org_id}:{payload.external_session_id}"},
            )

            # C3: resolve session_date in organization's configured timezone
            _, org_tz = await get_org_timezone(session, org_id)
            session_date = payload.started_at.astimezone(org_tz).date()

            ath_res = await session.execute(
                select(AthleteProfile).where(
                    AthleteProfile.organization_id == org_id,
                    AthleteProfile.athlete_code == payload.athlete_code,
                )
            )
            athlete = ath_res.scalar_one_or_none()
            if athlete is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Athlete code '{payload.athlete_code}' not found in organization",
                )

            # The day's EEE total, EA and alert depend on every session of this athlete, so
            # different sessions of one athlete must be serialized too. Always taken after
            # the external_session_id lock above, so the lock order cannot deadlock.
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": f"sports-scout-athlete:{athlete.id}"},
            )

            # Idempotent upsert on (organization_id, 'SPORTS_SCOUT_V2', external_session_id)
            existing_res = await session.execute(
                select(TrainingSession).where(
                    TrainingSession.organization_id == org_id,
                    TrainingSession.external_source == "SPORTS_SCOUT_V2",
                    TrainingSession.external_ref_id == payload.external_session_id,
                )
            )
            existing = existing_res.scalar_one_or_none()
            metrics_payload = {
                "sport": payload.sport,
                "intensity_summary": payload.intensity_summary.model_dump(),
                "key_tags": payload.key_tags,
                "started_at": payload.started_at.isoformat(),
            }

            if existing is None:
                ts = TrainingSession(
                    organization_id=org_id,
                    athlete_id=athlete.id,
                    session_date=session_date,
                    session_type=payload.session_type.upper(),
                    duration_min=payload.duration_min,
                    rpe_score=payload.rpe_score,
                    estimated_eee_kcal=Decimal(str(eee_kcal)),
                    external_source="SPORTS_SCOUT_V2",
                    external_ref_id=payload.external_session_id,
                    video_analysis_url=payload.video_analysis_url,
                    metrics=metrics_payload,
                )
                session.add(ts)
                action = "CREATED"
            else:
                existing.session_date = session_date
                existing.session_type = payload.session_type.upper()
                existing.duration_min = payload.duration_min
                existing.rpe_score = payload.rpe_score
                existing.estimated_eee_kcal = Decimal(str(eee_kcal))
                existing.video_analysis_url = payload.video_analysis_url
                existing.metrics = metrics_payload
                ts = existing
                action = "UPDATED"
            await session.flush()

            # C1: aggregate daily EEE across ALL sessions (including MANUAL) for EA
            day_eee_raw = (
                await session.execute(
                    select(func.coalesce(func.sum(TrainingSession.estimated_eee_kcal), 0)).where(
                        TrainingSession.athlete_id == athlete.id,
                        TrainingSession.session_date == session_date,
                    )
                )
            ).scalar_one()
            day_total_eee_kcal = round(float(day_eee_raw), 2)

            # Recalculate Energy Availability (EA) for session_date
            anthro = (
                await session.execute(
                    select(AthleteAnthropometry)
                    .where(AthleteAnthropometry.athlete_id == athlete.id)
                    .order_by(desc(AthleteAnthropometry.measured_at))
                    .limit(1)
                )
            ).scalar_one_or_none()
            food_logs = (
                await session.execute(
                    select(FoodLog).where(
                        FoodLog.athlete_id == athlete.id,
                        FoodLog.log_date == session_date,
                    )
                )
            ).scalars().all()
            day_intake_kcal = sum(float(l.total_kcal or 0) for l in food_logs)

            ea_result = None
            if anthro and anthro.ffm_kg and day_intake_kcal > 0:
                ea_result = calculate_energy_availability(
                    day_intake_kcal, day_total_eee_kcal, float(anthro.ffm_kg)
                )

            high_load_spike = eee_kcal > planned_eee + 300.0
            low_ea = bool(ea_result and ea_result["ea_kcal_per_kg_ffm"] < 30.0)
            alert_created = False

            if (high_load_spike or low_ea) and athlete.primary_dietitian_id:
                severity = "RED" if low_ea else "AMBER"
                target_rank = SEVERITY_RANK[severity]

                # C2: deduplicate alerts per training session; allow AMBER -> RED escalation once
                existing_notifs = (
                    await session.execute(
                        select(Notification.severity).where(
                            Notification.organization_id == org_id,
                            Notification.category == "SPORTS_SCOUT_HIGH_LOAD",
                            Notification.linked_entity_type == "TRAINING_SESSION",
                            Notification.linked_entity_id == ts.id,
                        )
                    )
                ).scalars().all()
                max_existing_rank = max(
                    (SEVERITY_RANK.get(s, 0) for s in existing_notifs),
                    default=-1,
                )

                if target_rank > max_existing_rank:
                    reason_text = (
                        f"EA ต่ำ ({ea_result['ea_kcal_per_kg_ffm']} kcal/kg FFM)"
                        if low_ea and ea_result
                        else f"ใช้พลังงานสูงกว่าแผน ({eee_kcal:.0f} kcal vs แผน {planned_eee:.0f} kcal)"
                    )
                    notif = Notification(
                        organization_id=org_id,
                        recipient_user_id=athlete.primary_dietitian_id,
                        severity=severity,
                        category="SPORTS_SCOUT_HIGH_LOAD",
                        title=f"แจ้งเตือนแมตช์หนัก Sports Scout v2 ({athlete.athlete_code})",
                        body=f"{reason_text} — แนะนำพิจารณาปรับมื้อ Post-Training Recovery CHO ทันที",
                        linked_entity_type="TRAINING_SESSION",
                        linked_entity_id=ts.id,
                    )
                    session.add(notif)
                    await session.flush()
                    alert_created = True

                    await ws_manager.publish_event(
                        session,
                        org_id,
                        "attention.alert_created",
                        {
                            "notification_id": str(notif.id),
                            "athlete_id": str(athlete.id),
                            "athlete_code": athlete.athlete_code,
                            "severity": severity,
                            "estimated_eee_kcal": eee_kcal,
                            "day_total_eee_kcal": day_total_eee_kcal,
                        },
                        recipient_user_id=athlete.primary_dietitian_id,
                    )

            return {
                "status": "ok",
                "action": action,
                "training_session_id": str(ts.id),
                "athlete_code": athlete.athlete_code,
                "session_date": session_date.isoformat(),
                "estimated_eee_kcal": eee_kcal,
                "day_total_eee_kcal": day_total_eee_kcal,
                "energy_availability": ea_result,
                "alert_created": alert_created,
            }
