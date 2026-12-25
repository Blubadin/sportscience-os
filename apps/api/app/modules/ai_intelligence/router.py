from datetime import date
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, require_roles
from app.modules.ai_intelligence.food_recognition import (
    analyze_food_log,
    apply_clarification_to_log,
)
from app.modules.ai_intelligence.weekly_summary import generate_weekly_summary
from app.modules.nutrition.schemas import FoodLogResponse

router = APIRouter(prefix="/api/v1/ai", tags=["AI Intelligence"])


class ClarificationRequest(BaseModel):
    portion_consumed: float = Field(default=1.0, gt=0.1, le=2.0)
    oil_usage_fat_delta_g: float = Field(default=0.0, ge=-25.0, le=40.0)
    answers: dict[str, Any] = Field(default_factory=dict)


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
    qa = {
        "portion_consumed": payload.portion_consumed,
        "oil_usage_fat_delta_g": payload.oil_usage_fat_delta_g,
        **payload.answers,
    }
    return await apply_clarification_to_log(session, current_user, log_id, qa)


@router.post("/athletes/{athlete_id}/weekly-summary")
async def weekly_summary(
    athlete_id: UUID,
    as_of_date: date | None = Query(default=None),
    current_user: CurrentUser = Depends(
        require_roles("SPORTS_DIETITIAN", "SPORTS_SCIENCE_STAFF", "ORG_ADMIN")
    ),
    session: AsyncSession = Depends(get_tenant_db),
) -> dict[str, Any]:
    return await generate_weekly_summary(
        session, current_user, athlete_id, as_of_date=as_of_date
    )
