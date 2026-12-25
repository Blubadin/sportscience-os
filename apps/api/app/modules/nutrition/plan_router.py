from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db
from app.modules.nutrition import plan_service
from app.modules.nutrition.calc_engine import calculate_rmr, get_periodized_macro_targets
from app.modules.nutrition.plan_schemas import (
    NutritionPlanCopyRequest,
    NutritionPlanCreateRequest,
    NutritionPlanResponse,
    NutritionPlanUpdateRequest,
)

router = APIRouter(prefix="/api/v1", tags=["Nutrition Plans & Calc Engine"])


@router.get("/nutrition/calc/targets")
async def calc_targets(
    weight_kg: float = Query(..., gt=20, le=250),
    day_type: str = Query(default="MODERATE"),
    height_cm: float | None = Query(default=None, gt=100, le=250),
    age: int | None = Query(default=None, ge=10, le=80),
    sex: str | None = Query(default=None),
    ffm_kg: float | None = Query(default=None, gt=10, le=200),
) -> dict:
    targets = get_periodized_macro_targets(weight_kg, day_type)
    if height_cm is not None and age is not None and sex is not None:
        rmr = calculate_rmr(weight_kg, height_cm, age, sex, ffm_kg=ffm_kg)
        targets["rmr_kcal"] = rmr.rmr_kcal
        targets["rmr_formula"] = rmr.formula
    return targets


@router.get("/nutrition-plans/templates", response_model=list[NutritionPlanResponse])
async def list_plan_templates(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[NutritionPlanResponse]:
    return await plan_service.list_templates(session, current_user)


@router.post(
    "/nutrition-plans",
    response_model=NutritionPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_plan(
    payload: NutritionPlanCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> NutritionPlanResponse:
    return await plan_service.create_nutrition_plan(session, current_user, payload)


@router.put("/nutrition-plans/{plan_id}", response_model=NutritionPlanResponse)
async def update_plan(
    plan_id: UUID,
    payload: NutritionPlanUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> NutritionPlanResponse:
    return await plan_service.update_nutrition_plan_versioned(
        session, current_user, plan_id, payload
    )


@router.post(
    "/nutrition-plans/{plan_id}/copy",
    response_model=NutritionPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
async def copy_plan(
    plan_id: UUID,
    payload: NutritionPlanCopyRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> NutritionPlanResponse:
    return await plan_service.copy_nutrition_plan(
        session, current_user, plan_id, payload
    )


@router.get(
    "/athletes/{athlete_id}/plans/active",
    response_model=NutritionPlanResponse | None,
)
async def get_active_plan(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> NutritionPlanResponse | None:
    return await plan_service.get_active_plan(session, current_user, athlete_id)


@router.get(
    "/athletes/{athlete_id}/plans/history",
    response_model=list[NutritionPlanResponse],
)
async def get_plan_history(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[NutritionPlanResponse]:
    return await plan_service.get_plan_history(session, current_user, athlete_id)
