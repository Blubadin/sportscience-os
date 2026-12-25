from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, verify_athlete_access
from app.models import TrainingSession

router = APIRouter(prefix="/api/v1", tags=["Sports Science — Training"])


class TrainingSessionCreateRequest(BaseModel):
    session_date: date | None = None
    session_type: str = Field(..., min_length=2, max_length=64)
    duration_min: int = Field(..., gt=0, le=600)
    rpe_score: int = Field(..., ge=1, le=10)
    estimated_eee_kcal: Decimal | None = Field(default=None, ge=0)
    video_analysis_url: str | None = None
    metrics: dict = Field(default_factory=dict)


class TrainingSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    athlete_id: UUID
    session_date: date
    session_type: str
    duration_min: int
    rpe_score: int | None = None
    srpe_load: int | None = None
    estimated_eee_kcal: Decimal | None = None
    external_source: str | None = None
    external_ref_id: str | None = None
    video_analysis_url: str | None = None
    metrics: dict = Field(default_factory=dict)
    created_at: datetime


class TrainingLoadSummary(BaseModel):
    sessions: list[TrainingSessionResponse]
    acute_load_7d: int
    chronic_load_28d_avg: float
    acwr: float | None = None
    total_eee_7d_kcal: float


def compute_acwr(sessions: list[TrainingSession], *, as_of: date | None = None) -> dict:
    ref = as_of or date.today()
    start_7 = ref - timedelta(days=6)
    start_28 = ref - timedelta(days=27)

    acute_7d = sum(
        int(s.srpe_load or 0) for s in sessions if start_7 <= s.session_date <= ref
    )
    total_28d = sum(
        int(s.srpe_load or 0) for s in sessions if start_28 <= s.session_date <= ref
    )
    chronic_avg = round(total_28d / 4.0, 2)
    acwr = round(acute_7d / chronic_avg, 2) if chronic_avg > 0 else None
    eee_7d = round(
        sum(
            float(s.estimated_eee_kcal or 0)
            for s in sessions
            if start_7 <= s.session_date <= ref
        ),
        1,
    )
    return {
        "acute_load_7d": acute_7d,
        "chronic_load_28d_avg": chronic_avg,
        "acwr": acwr,
        "total_eee_7d_kcal": eee_7d,
    }


@router.get(
    "/athletes/{athlete_id}/training-sessions",
    response_model=TrainingLoadSummary,
)
async def list_training_sessions(
    athlete_id: UUID,
    days: int = Query(default=28, ge=7, le=180),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> TrainingLoadSummary:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "training_recovery"
    )
    since = date.today() - timedelta(days=days)
    res = await session.execute(
        select(TrainingSession)
        .where(
            TrainingSession.athlete_id == athlete.id,
            TrainingSession.session_date >= since,
        )
        .order_by(desc(TrainingSession.session_date), desc(TrainingSession.created_at))
    )
    rows = list(res.scalars().all())
    metrics = compute_acwr(rows)
    return TrainingLoadSummary(
        sessions=[TrainingSessionResponse.model_validate(r) for r in rows],
        **metrics,
    )


@router.post(
    "/athletes/{athlete_id}/training-sessions",
    response_model=TrainingSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_training_session(
    athlete_id: UUID,
    payload: TrainingSessionCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> TrainingSessionResponse:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "training_recovery"
    )
    row = TrainingSession(
        organization_id=athlete.organization_id,
        athlete_id=athlete.id,
        session_date=payload.session_date or date.today(),
        session_type=payload.session_type.upper(),
        duration_min=payload.duration_min,
        rpe_score=payload.rpe_score,
        estimated_eee_kcal=payload.estimated_eee_kcal,
        external_source="MANUAL",
        video_analysis_url=payload.video_analysis_url,
        metrics=payload.metrics,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return TrainingSessionResponse.model_validate(row)
