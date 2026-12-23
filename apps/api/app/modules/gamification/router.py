from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, require_roles
from app.modules.gamification import engine
from app.modules.gamification.schemas import (
    NudgeRequest,
    NudgeResponse,
    RolloverRequest,
    RolloverResponse,
    StreakSettingsUpdateRequest,
    StreakStatusResponse,
)

router = APIRouter(prefix="/api/v1", tags=["Gamification (Fueling Flame)"])


@router.get("/athletes/{athlete_id}/streak", response_model=StreakStatusResponse)
async def get_athlete_streak(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> StreakStatusResponse:
    return await engine.get_streak_status(session, current_user, athlete_id)


@router.patch(
    "/athletes/{athlete_id}/streak/settings",
    response_model=StreakStatusResponse,
)
async def patch_streak_settings(
    athlete_id: UUID,
    payload: StreakSettingsUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> StreakStatusResponse:
    return await engine.update_streak_settings(
        session, current_user, athlete_id, payload
    )


@router.post("/athletes/{athlete_id}/streak/nudge", response_model=NudgeResponse)
async def nudge_athlete_streak(
    athlete_id: UUID,
    payload: NudgeRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> NudgeResponse:
    return await engine.send_dietitian_nudge(
        session, current_user, athlete_id, payload.message
    )


@router.post(
    "/internal/gamification/run-rollover",
    response_model=RolloverResponse,
)
async def run_rollover(
    payload: RolloverRequest,
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN", "SPORTS_DIETITIAN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> RolloverResponse:
    target_org = payload.organization_id or current_user.organization_id
    return await engine.evaluate_daily_rollover(
        session, target_org, now_utc=payload.now_utc
    )
