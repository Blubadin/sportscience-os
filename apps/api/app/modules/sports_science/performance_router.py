from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, verify_athlete_access
from app.models import PerformanceTest

router = APIRouter(prefix="/api/v1", tags=["Sports Science — Performance"])


class PerformanceTestCreateRequest(BaseModel):
    test_date: date | None = None
    test_type: str = Field(..., min_length=2, max_length=64)
    value: Decimal
    unit: str = Field(..., min_length=1, max_length=32)
    percentile_norm: Decimal | None = Field(default=None, ge=0, le=100)
    notes: str | None = None


class PerformanceTestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    athlete_id: UUID
    test_date: date
    test_type: str
    value: Decimal
    unit: str
    percentile_norm: Decimal | None = None
    notes: str | None = None
    created_at: datetime


@router.get(
    "/athletes/{athlete_id}/performance-tests",
    response_model=list[PerformanceTestResponse],
)
async def list_performance_tests(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[PerformanceTestResponse]:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "training_recovery"
    )
    res = await session.execute(
        select(PerformanceTest)
        .where(PerformanceTest.athlete_id == athlete.id)
        .order_by(desc(PerformanceTest.test_date), desc(PerformanceTest.created_at))
        .limit(100)
    )
    return [PerformanceTestResponse.model_validate(r) for r in res.scalars().all()]


@router.post(
    "/athletes/{athlete_id}/performance-tests",
    response_model=PerformanceTestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_performance_test(
    athlete_id: UUID,
    payload: PerformanceTestCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> PerformanceTestResponse:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "training_recovery"
    )
    row = PerformanceTest(
        organization_id=athlete.organization_id,
        athlete_id=athlete.id,
        test_date=payload.test_date or date.today(),
        test_type=payload.test_type.upper(),
        value=payload.value,
        unit=payload.unit,
        percentile_norm=payload.percentile_norm,
        notes=payload.notes,
        recorded_by=current_user.id,
    )
    session.add(row)
    await session.flush()
    return PerformanceTestResponse.model_validate(row)
