from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Select, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AppAsyncSessionLocal, set_tenant_context
from app.core.security import decode_token
from app.models import AthleteCareAssignment, AthleteProfile, DataConsent, User

bearer_scheme = HTTPBearer(auto_error=False)

AccessScope = Literal[
    "profile_core",
    "detailed_food_logs",
    "nutrition_summary",
    "meal_plan",
    "medical_notes",
    "training_recovery",
    "display_mode",
    "anthropometry",
    "consent_manage",
    "chat",
]


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    organization_id: UUID
    email: str
    full_name: str
    role: str


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    try:
        payload = decode_token(credentials.credentials, expected_type="access")
        user_id = UUID(payload["sub"])
        org_id = UUID(payload["org_id"])
        role = str(payload["role"])
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    async with AppAsyncSessionLocal() as session:
        async with session.begin():
            await set_tenant_context(session, org_id, user_id, role)
            user = await session.get(User, user_id)
            if user is None or not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User account not found or inactive",
                )
            return CurrentUser(
                id=user.id,
                organization_id=user.organization_id,
                email=user.email,
                full_name=user.full_name,
                role=user.role,
            )


async def get_tenant_db(
    current_user: CurrentUser = Depends(get_current_user),
) -> AsyncGenerator[AsyncSession, None]:
    """Yield an RLS-scoped NOBYPASSRLS session bound to the authenticated user's org."""
    async with AppAsyncSessionLocal() as session:
        await set_tenant_context(
            session,
            current_user.organization_id,
            current_user.id,
            current_user.role,
        )
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def require_roles(*allowed_roles: str) -> Callable:
    async def _guard(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not permitted for this action",
            )
        return current_user

    return _guard


async def get_active_consent(
    session: AsyncSession,
    athlete_id: UUID,
) -> DataConsent | None:
    """Return the most recent non-revoked PDPA consent row for an athlete."""
    result = await session.execute(
        select(DataConsent)
        .where(
            DataConsent.athlete_id == athlete_id,
            DataConsent.revoked_at.is_(None),
        )
        .order_by(desc(DataConsent.consented_at))
        .limit(1)
    )
    return result.scalar_one_or_none()


def filter_accessible_athletes(query: Select, current_user: CurrentUser) -> Select:
    """Limit a query on AthleteProfile to the athletes `profile_core` access allows."""
    query = query.where(AthleteProfile.organization_id == current_user.organization_id)
    if current_user.role == "ORG_ADMIN":
        return query
    if current_user.role == "ATHLETE":
        return query.where(AthleteProfile.user_id == current_user.id)
    assigned = AthleteProfile.id.in_(
        select(AthleteCareAssignment.athlete_id).where(
            AthleteCareAssignment.staff_user_id == current_user.id
        )
    )
    if current_user.role == "SPORTS_DIETITIAN":
        return query.where(assigned | (AthleteProfile.primary_dietitian_id == current_user.id))
    return query.where(assigned)


async def get_care_assignment(
    session: AsyncSession,
    athlete_id: UUID,
    staff_user_id: UUID,
) -> AthleteCareAssignment | None:
    result = await session.execute(
        select(AthleteCareAssignment).where(
            AthleteCareAssignment.athlete_id == athlete_id,
            AthleteCareAssignment.staff_user_id == staff_user_id,
        )
    )
    return result.scalar_one_or_none()


def compute_allowed_tabs(
    role: str,
    *,
    has_nutrition_summary_consent: bool,
    is_assigned: bool,
    is_own_athlete: bool,
) -> list[str]:
    """Compute server-authoritative profile tabs based on RBAC Privacy Wall Matrix."""
    if role == "ORG_ADMIN":
        return ["overview", "training", "performance", "recovery"]
    if role == "ATHLETE":
        if not is_own_athlete:
            return []
        return [
            "overview",
            "nutrition",
            "training",
            "performance",
            "recovery",
            "video",
            "communication",
        ]
    if role == "SPORTS_DIETITIAN":
        if not is_assigned:
            return []
        return [
            "overview",
            "nutrition",
            "training",
            "performance",
            "recovery",
            "video",
            "communication",
        ]
    if role == "SC_COACH":
        if not is_assigned:
            return []
        tabs = ["overview"]
        if has_nutrition_summary_consent:
            tabs.append("nutrition")
        tabs.extend(["training", "performance", "recovery", "video", "communication"])
        return tabs
    if role == "SPORTS_SCIENCE_STAFF":
        if not is_assigned:
            return []
        return [
            "overview",
            "nutrition",
            "training",
            "performance",
            "recovery",
            "video",
            "communication",
        ]
    return []


async def verify_athlete_access(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    scope: AccessScope,
) -> AthleteProfile:
    """Enforce 3-layer RBAC Privacy Wall:
    1) Tenant isolation (organization_id)
    2) Care assignment (or own athlete record)
    3) Domain scope & PDPA consent gating
    """
    athlete = await session.get(AthleteProfile, athlete_id)
    if athlete is None or athlete.organization_id != current_user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Athlete not found",
        )

    role = current_user.role
    is_own = athlete.user_id == current_user.id

    # ATHLETE can only access their own record
    if role == "ATHLETE":
        if not is_own:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Athletes may only access their own data",
            )
        if scope in {"display_mode"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only sports dietitians or admins may change display mode",
            )
        return athlete

    # ORG_ADMIN: org/team/profile/consent management, no detailed health logs
    if role == "ORG_ADMIN":
        if scope in {"profile_core", "anthropometry", "consent_manage", "training_recovery"}:
            return athlete
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"ORG_ADMIN does not have access to scope '{scope}'",
        )

    # Coaches and sports science staff only reach athletes assigned to them
    if role in {"SC_COACH", "SPORTS_SCIENCE_STAFF"}:
        staff_assignment = await get_care_assignment(session, athlete.id, current_user.id)
        if staff_assignment is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Athlete is not assigned to this staff member",
            )
        if scope == "nutrition_summary" and not staff_assignment.can_view_nutrition_summary:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Nutrition summary permission not granted",
            )

    # Strict SC_COACH Privacy Wall
    if role == "SC_COACH":
        if scope == "detailed_food_logs":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="SC_COACH is denied access to detailed food logs",
            )
        if scope in {"medical_notes", "display_mode", "meal_plan", "consent_manage"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"SC_COACH is denied access to scope '{scope}'",
            )
        if scope == "nutrition_summary":
            consent = await get_active_consent(session, athlete.id)
            if consent is None or not consent.share_nutrition_summary_with_coach:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Active PDPA consent required for coach to view nutrition summary",
                )
            return athlete
        return athlete

    # SPORTS_DIETITIAN: full access on assigned athletes
    if role == "SPORTS_DIETITIAN":
        assignment = await get_care_assignment(session, athlete.id, current_user.id)
        is_primary = athlete.primary_dietitian_id == current_user.id
        if assignment is None and not is_primary:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Athlete is not assigned to this dietitian",
            )
        if scope == "detailed_food_logs" and assignment is not None and not is_primary:
            if not assignment.can_view_detailed_food_logs:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Detailed food log permission not granted",
                )
        return athlete

    # SPORTS_SCIENCE_STAFF: summary-level nutrition, full sports science
    if role == "SPORTS_SCIENCE_STAFF":
        if scope == "detailed_food_logs":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Sports science staff only have summary access to food logs",
            )
        if scope in {"display_mode", "meal_plan", "consent_manage"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"SPORTS_SCIENCE_STAFF cannot perform '{scope}'",
            )
        return athlete

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied",
    )
