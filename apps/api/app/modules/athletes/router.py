from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, require_roles
from app.modules.athletes import care_team_service, service
from app.modules.athletes.schemas import (
    AnthropometryCreateRequest,
    AnthropometryResponse,
    AthleteCreateRequest,
    AthleteListItem,
    AthleteProfileResponse,
    CareAssignmentRequest,
    CareTeamMemberResponse,
    DetailedFoodLogItem,
    DisplayModeUpdateRequest,
    NutritionSummaryResponse,
    StaffUserResponse,
)

router = APIRouter(prefix="/api/v1/athletes", tags=["Athletes"])


@router.get("", response_model=list[AthleteListItem])
async def list_athletes(
    team_id: UUID | None = Query(default=None),
    care_status: str | None = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[AthleteListItem]:
    return await service.list_athletes(
        session, current_user, team_id=team_id, care_status=care_status
    )


@router.post(
    "",
    response_model=AthleteProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_athlete(
    payload: AthleteCreateRequest,
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN", "SPORTS_DIETITIAN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> AthleteProfileResponse:
    return await service.create_athlete(session, current_user, payload)


@router.get("/{athlete_id}/profile", response_model=AthleteProfileResponse)
async def get_profile(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> AthleteProfileResponse:
    return await service.get_athlete_profile(session, current_user, athlete_id)


@router.patch("/{athlete_id}/display-mode", response_model=AthleteProfileResponse)
async def patch_display_mode(
    athlete_id: UUID,
    payload: DisplayModeUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> AthleteProfileResponse:
    return await service.update_display_mode(
        session, current_user, athlete_id, payload
    )


@router.get(
    "/{athlete_id}/anthropometry",
    response_model=list[AnthropometryResponse],
)
async def get_anthropometry(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[AnthropometryResponse]:
    return await service.list_anthropometry(session, current_user, athlete_id)


@router.post(
    "/{athlete_id}/anthropometry",
    response_model=AnthropometryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_anthropometry(
    athlete_id: UUID,
    payload: AnthropometryCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> AnthropometryResponse:
    return await service.add_anthropometry(session, current_user, athlete_id, payload)


@router.get(
    "/{athlete_id}/food-logs/detail",
    response_model=list[DetailedFoodLogItem],
)
async def get_detailed_food_logs(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[DetailedFoodLogItem]:
    return await service.get_detailed_food_logs(session, current_user, athlete_id)


@router.get(
    "/{athlete_id}/nutrition-summary",
    response_model=NutritionSummaryResponse,
)
async def get_nutrition_summary(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> NutritionSummaryResponse:
    return await service.get_nutrition_summary(session, current_user, athlete_id)


@router.get("/care-team/assignable-staff", response_model=list[StaffUserResponse])
async def list_assignable_staff(
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[StaffUserResponse]:
    return await care_team_service.list_assignable_staff(session, current_user)


@router.get("/{athlete_id}/care-team", response_model=list[CareTeamMemberResponse])
async def get_care_team(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[CareTeamMemberResponse]:
    return await care_team_service.get_care_team(session, current_user, athlete_id)


@router.put(
    "/{athlete_id}/care-team/{staff_user_id}",
    response_model=list[CareTeamMemberResponse],
)
async def put_care_team_member(
    athlete_id: UUID,
    staff_user_id: UUID,
    payload: CareAssignmentRequest,
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[CareTeamMemberResponse]:
    return await care_team_service.assign_staff(
        session, current_user, athlete_id, staff_user_id, payload
    )


@router.delete(
    "/{athlete_id}/care-team/{staff_user_id}",
    response_model=list[CareTeamMemberResponse],
)
async def delete_care_team_member(
    athlete_id: UUID,
    staff_user_id: UUID,
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[CareTeamMemberResponse]:
    return await care_team_service.remove_staff(
        session, current_user, athlete_id, staff_user_id
    )
