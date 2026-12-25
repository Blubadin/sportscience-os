from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, require_roles, verify_athlete_access
from app.core.storage import MAX_UPLOAD_BYTES, upload_meal_photo
from app.modules.nutrition import service
from app.modules.nutrition.schemas import (
    CustomFoodCreateRequest,
    FoodItemResponse,
    FoodLogConfirmRequest,
    FoodLogCreateRequest,
    FoodLogPreviewResponse,
    FoodLogResponse,
    FoodLogVerifyRequest,
    HydrationLogCreateRequest,
    HydrationLogResponse,
)

router = APIRouter(prefix="/api/v1", tags=["Nutrition"])


@router.get("/foods/search", response_model=list[FoodItemResponse])
async def search_foods(
    q: str = Query(default=""),
    source: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[FoodItemResponse]:
    items = await service.search_foods(session, q=q, source=source, limit=limit)
    return await service.food_responses_for_viewer(session, current_user, items)


@router.post(
    "/foods/custom",
    response_model=FoodItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_custom_food(
    payload: CustomFoodCreateRequest,
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN", "SPORTS_DIETITIAN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> FoodItemResponse:
    item = await service.create_custom_food(session, current_user, payload)
    return FoodItemResponse.model_validate(item)


@router.post(
    "/athletes/{athlete_id}/food-logs/upload-photo",
    status_code=status.HTTP_201_CREATED,
)
async def upload_photo(
    athlete_id: UUID,
    file: UploadFile = File(...),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> dict[str, str]:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "detailed_food_logs"
    )
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    return await run_in_threadpool(
        upload_meal_photo,
        organization_id=athlete.organization_id,
        athlete_id=athlete.id,
        data=data,
        content_type=file.content_type or "",
    )


@router.post(
    "/athletes/{athlete_id}/food-logs",
    response_model=FoodLogResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_food_log(
    athlete_id: UUID,
    payload: FoodLogCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> FoodLogResponse:
    return await service.create_food_log(session, current_user, athlete_id, payload)


@router.get(
    "/athletes/{athlete_id}/food-logs",
    response_model=list[FoodLogResponse],
)
async def list_athlete_food_logs(
    athlete_id: UUID,
    log_date: date | None = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[FoodLogResponse]:
    return await service.list_athlete_food_logs(
        session, current_user, athlete_id, log_date=log_date
    )


@router.get("/food-logs/{log_id}", response_model=FoodLogResponse)
async def get_food_log(
    log_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> FoodLogResponse:
    return await service.get_food_log(session, current_user, log_id)


@router.patch("/food-logs/{log_id}/confirm", response_model=FoodLogResponse)
async def confirm_food_log(
    log_id: UUID,
    payload: FoodLogConfirmRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> FoodLogResponse:
    return await service.confirm_food_log(session, current_user, log_id, payload)


@router.post("/food-logs/{log_id}/preview", response_model=FoodLogPreviewResponse)
async def preview_food_log(
    log_id: UUID,
    payload: FoodLogConfirmRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> FoodLogPreviewResponse:
    return await service.preview_food_log(session, current_user, log_id, payload)


@router.get("/nutrition/review-queue", response_model=list[FoodLogResponse])
async def review_queue(
    current_user: CurrentUser = Depends(require_roles("SPORTS_DIETITIAN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[FoodLogResponse]:
    return await service.get_review_queue(session, current_user)


@router.post("/food-logs/{log_id}/verify", response_model=FoodLogResponse)
async def verify_food_log(
    log_id: UUID,
    payload: FoodLogVerifyRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> FoodLogResponse:
    return await service.verify_food_log(session, current_user, log_id, payload)


@router.post("/food-logs/{log_id}/acknowledge", response_model=FoodLogResponse)
async def acknowledge_food_log(
    log_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> FoodLogResponse:
    return await service.acknowledge_food_log(session, current_user, log_id)


@router.post(
    "/athletes/{athlete_id}/hydration-logs",
    response_model=HydrationLogResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_hydration_log(
    athlete_id: UUID,
    payload: HydrationLogCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> HydrationLogResponse:
    return await service.create_hydration_log(
        session, current_user, athlete_id, payload
    )


@router.get(
    "/athletes/{athlete_id}/hydration-logs",
    response_model=list[HydrationLogResponse],
)
async def list_hydration_logs(
    athlete_id: UUID,
    log_date: date | None = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[HydrationLogResponse]:
    return await service.list_hydration_logs(
        session, current_user, athlete_id, log_date=log_date
    )
