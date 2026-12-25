from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, verify_athlete_access
from app.models import Notification, RecoveryLog
from app.modules.gamification.engine import record_activity

router = APIRouter(prefix="/api/v1", tags=["Sports Science — Recovery"])


class RecoveryLogUpsertRequest(BaseModel):
    log_date: date | None = None
    sleep_hours: Decimal | None = Field(default=None, ge=0, le=24)
    sleep_quality: int | None = Field(default=None, ge=1, le=5)
    muscle_soreness: int | None = Field(default=None, ge=1, le=5)
    fatigue_score: int | None = Field(default=None, ge=1, le=5)
    mood_score: int | None = Field(default=None, ge=1, le=5)
    gi_distress_flag: bool = False
    notes: str | None = None


class RecoveryLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    athlete_id: UUID
    log_date: date
    sleep_hours: Decimal | None = None
    sleep_quality: int | None = None
    muscle_soreness: int | None = None
    fatigue_score: int | None = None
    mood_score: int | None = None
    gi_distress_flag: bool | None = None
    notes: str | None = None
    created_at: datetime


@router.get(
    "/athletes/{athlete_id}/recovery-logs",
    response_model=list[RecoveryLogResponse],
)
async def list_recovery_logs(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[RecoveryLogResponse]:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "training_recovery"
    )
    res = await session.execute(
        select(RecoveryLog)
        .where(RecoveryLog.athlete_id == athlete.id)
        .order_by(desc(RecoveryLog.log_date))
        .limit(60)
    )
    return [RecoveryLogResponse.model_validate(r) for r in res.scalars().all()]


@router.post(
    "/athletes/{athlete_id}/recovery-logs",
    response_model=RecoveryLogResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upsert_recovery_log(
    athlete_id: UUID,
    payload: RecoveryLogUpsertRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> RecoveryLogResponse:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "training_recovery"
    )
    target_date = payload.log_date or date.today()
    existing = (
        await session.execute(
            select(RecoveryLog).where(
                RecoveryLog.athlete_id == athlete.id,
                RecoveryLog.log_date == target_date,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        row = RecoveryLog(
            organization_id=athlete.organization_id,
            athlete_id=athlete.id,
            log_date=target_date,
            sleep_hours=payload.sleep_hours,
            sleep_quality=payload.sleep_quality,
            muscle_soreness=payload.muscle_soreness,
            fatigue_score=payload.fatigue_score,
            mood_score=payload.mood_score,
            gi_distress_flag=payload.gi_distress_flag,
            notes=payload.notes,
        )
        session.add(row)
    else:
        existing.sleep_hours = payload.sleep_hours
        existing.sleep_quality = payload.sleep_quality
        existing.muscle_soreness = payload.muscle_soreness
        existing.fatigue_score = payload.fatigue_score
        existing.mood_score = payload.mood_score
        existing.gi_distress_flag = payload.gi_distress_flag
        existing.notes = payload.notes
        row = existing

    await session.flush()

    if payload.gi_distress_flag and athlete.primary_dietitian_id:
        session.add(
            Notification(
                organization_id=athlete.organization_id,
                recipient_user_id=athlete.primary_dietitian_id,
                severity="AMBER",
                category="GI_DISTRESS",
                title=f"แจ้งเตือนอาการทางเดินอาหาร ({athlete.athlete_code})",
                body="นักกีฬารายงานอาการท้องอืด/ปวดท้องขณะซ้อม ควรทบทวนใยอาหารและไขมันมื้อก่อนซ้อม",
                linked_entity_type="RECOVERY_LOG",
                linked_entity_id=row.id,
            )
        )
        await session.flush()

    # Hook into Fueling Flame gamification
    await record_activity(
        session,
        athlete.id,
        "RECOVERY_CHECKIN",
        ref_entity_id=row.id,
    )
    return RecoveryLogResponse.model_validate(row)
