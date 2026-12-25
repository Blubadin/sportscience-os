from datetime import date
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, require_roles
from app.modules.ai_intelligence.food_recognition import (
    analyze_food_log,
    apply_clarification_to_log,
    get_ai_photo_status,
)
from app.modules.ai_intelligence.weekly_summary import generate_weekly_summary
from app.modules.nutrition.schemas import ClarificationAnswer, FoodLogResponse

router = APIRouter(prefix="/api/v1/ai", tags=["AI Intelligence"])


class ClarificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: list[ClarificationAnswer] = Field(default_factory=list, max_length=2)


class AIPhotoStatusResponse(BaseModel):
    status: Literal["AVAILABLE", "OFF", "AGE", "CONSENT"]


@router.get("/athletes/{athlete_id}/photo-status", response_model=AIPhotoStatusResponse)
async def ai_photo_status(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> AIPhotoStatusResponse:
    return AIPhotoStatusResponse(
        status=await get_ai_photo_status(session, current_user, athlete_id)
    )


@router.post("/food-logs/{log_id}/analyze", response_model=FoodLogResponse)
async def analyze_log(
    log_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> FoodLogResponse:
    return await analyze_food_log(session, current_user, log_id)


@router.post("/food-logs/{log_id}/clarify", response_model=FoodLogResponse)
async def clarify_log(
    log_id: UUID,
    payload: ClarificationRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> FoodLogResponse:
    return await apply_clarification_to_log(
        session, current_user, log_id, payload.answers
    )


@router.post("/athletes/{athlete_id}/weekly-summary")
async def weekly_summary(
    athlete_id: UUID,
    as_of_date: date | None = Query(default=None),
    current_user: CurrentUser = Depends(
        require_roles("SPORTS_DIETITIAN", "SPORTS_SCIENCE_STAFF")
    ),
    session: AsyncSession = Depends(get_tenant_db),
) -> dict[str, Any]:
    return await generate_weekly_summary(
        session, current_user, athlete_id, as_of_date=as_of_date
    )
