from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_current_user, get_tenant_db, require_roles
from app.modules.iam import service
from app.modules.iam.schemas import (
    ConsentCreateRequest,
    ConsentResponse,
    InviteRequest,
    InviteResponse,
    LoginRequest,
    RefreshRequest,
    TeamSummary,
    TokenResponse,
    UserSummary,
)

router = APIRouter(prefix="/api/v1", tags=["IAM & PDPA Consent"])


@router.post("/auth/login", response_model=TokenResponse)
async def login(payload: LoginRequest) -> TokenResponse:
    return await service.authenticate_user(payload.email, payload.password)


@router.post("/auth/refresh", response_model=TokenResponse)
async def refresh(payload: RefreshRequest) -> TokenResponse:
    return await service.refresh_user_tokens(payload.refresh_token)


@router.get("/auth/me", response_model=UserSummary)
async def get_me(current_user: CurrentUser = Depends(get_current_user)) -> UserSummary:
    return UserSummary(
        id=current_user.id,
        organization_id=current_user.organization_id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,
        is_active=True,
    )


@router.post(
    "/iam/invite",
    response_model=InviteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def invite_member(
    payload: InviteRequest,
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN", "SPORTS_DIETITIAN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> InviteResponse:
    user = await service.invite_user(session, current_user, payload)
    return InviteResponse(user=UserSummary.model_validate(user))


@router.get("/teams", response_model=list[TeamSummary])
async def list_teams(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[TeamSummary]:
    teams = await service.list_teams(session, current_user)
    return [TeamSummary.model_validate(t) for t in teams]


@router.get(
    "/athletes/{athlete_id}/consents",
    response_model=list[ConsentResponse],
)
async def get_consents(
    athlete_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[ConsentResponse]:
    consents = await service.list_athlete_consents(session, current_user, athlete_id)
    return [ConsentResponse.model_validate(c) for c in consents]


@router.post(
    "/athletes/{athlete_id}/consents",
    response_model=ConsentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_consent(
    athlete_id: UUID,
    payload: ConsentCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> ConsentResponse:
    consent = await service.create_athlete_consent(
        session, current_user, athlete_id, payload
    )
    return ConsentResponse.model_validate(consent)


@router.post(
    "/athletes/{athlete_id}/consents/{consent_id}/revoke",
    response_model=ConsentResponse,
)
async def revoke_consent(
    athlete_id: UUID,
    consent_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_tenant_db),
) -> ConsentResponse:
    consent = await service.revoke_athlete_consent(
        session, current_user, athlete_id, consent_id
    )
    return ConsentResponse.model_validate(consent)
