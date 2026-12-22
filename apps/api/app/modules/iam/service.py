from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.database import AsyncSessionLocal
from app.core.rbac import CurrentUser, verify_athlete_access
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import DataConsent, Team, User
from app.modules.iam.schemas import (
    ConsentCreateRequest,
    InviteRequest,
    TokenResponse,
    UserSummary,
)


async def authenticate_user(email: str, password: str) -> TokenResponse:
    """Authenticate by email/password via owner session (pre-tenant discovery only)."""
    normalized = email.strip().lower()
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(User).where(User.email == normalized))
        user = res.scalar_one_or_none()
        if (
            user is None
            or not user.is_active
            or not user.password_hash
            or not verify_password(password, user.password_hash)
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )
        return TokenResponse(
            access_token=create_access_token(user.id, user.organization_id, user.role),
            refresh_token=create_refresh_token(user.id, user.organization_id, user.role),
            user=UserSummary.model_validate(user),
        )


async def refresh_user_tokens(refresh_token: str) -> TokenResponse:
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
        user_id = UUID(payload["sub"])
    except (ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        ) from exc

    async with AsyncSessionLocal() as session:
        user = await session.get(User, user_id)
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive",
            )
        return TokenResponse(
            access_token=create_access_token(user.id, user.organization_id, user.role),
            refresh_token=create_refresh_token(user.id, user.organization_id, user.role),
            user=UserSummary.model_validate(user),
        )


async def invite_user(
    session: AsyncSession,
    current_user: CurrentUser,
    payload: InviteRequest,
) -> User:
    if current_user.role == "SPORTS_DIETITIAN" and payload.role not in {"ATHLETE"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sports dietitians may only invite ATHLETE accounts",
        )

    normalized_email = payload.email.strip().lower()
    # Check global uniqueness across all tenants via owner read to avoid leaking tenant info
    async with AsyncSessionLocal() as check_session:
        existing = await check_session.execute(
            select(User.id).where(User.email == normalized_email)
        )
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email address is already registered",
            )

    new_user = User(
        organization_id=current_user.organization_id,
        email=normalized_email,
        password_hash=hash_password(payload.temporary_password),
        full_name=payload.full_name.strip(),
        role=payload.role,
        is_active=True,
    )
    session.add(new_user)
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="INVITE_USER",
        entity_type="USER",
        entity_id=new_user.id,
        after_state={"email": new_user.email, "role": new_user.role},
    )
    return new_user


async def list_teams(session: AsyncSession, current_user: CurrentUser) -> list[Team]:
    res = await session.execute(
        select(Team)
        .where(Team.organization_id == current_user.organization_id)
        .order_by(Team.name)
    )
    return list(res.scalars().all())


async def list_athlete_consents(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
) -> list[DataConsent]:
    await verify_athlete_access(session, current_user, athlete_id, "profile_core")
    res = await session.execute(
        select(DataConsent)
        .where(DataConsent.athlete_id == athlete_id)
        .order_by(desc(DataConsent.consented_at))
    )
    return list(res.scalars().all())


async def create_athlete_consent(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    payload: ConsentCreateRequest,
) -> DataConsent:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "consent_manage"
    )
    now = datetime.now(timezone.utc)

    # Mark any prior active consents as superseded (revoked_at set) while preserving history
    await session.execute(
        update(DataConsent)
        .where(
            DataConsent.athlete_id == athlete.id,
            DataConsent.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    consent = DataConsent(
        organization_id=current_user.organization_id,
        athlete_id=athlete.id,
        consent_version=payload.consent_version,
        share_nutrition_summary_with_coach=payload.share_nutrition_summary_with_coach,
        allow_ai_food_processing=payload.allow_ai_food_processing,
        consented_at=now,
    )
    session.add(consent)
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="UPDATE_PDPA_CONSENT",
        entity_type="DATA_CONSENT",
        entity_id=consent.id,
        after_state={
            "athlete_id": str(athlete.id),
            "consent_version": consent.consent_version,
            "share_nutrition_summary_with_coach": consent.share_nutrition_summary_with_coach,
            "allow_ai_food_processing": consent.allow_ai_food_processing,
        },
        reason=payload.reason,
    )
    return consent


async def revoke_athlete_consent(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    consent_id: UUID,
) -> DataConsent:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "consent_manage"
    )
    consent = await session.get(DataConsent, consent_id)
    if consent is None or consent.athlete_id != athlete.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consent record not found",
        )
    if consent.revoked_at is None:
        consent.revoked_at = datetime.now(timezone.utc)
        await session.flush()
        await record_audit_log(
            session,
            organization_id=current_user.organization_id,
            actor_user_id=current_user.id,
            action="REVOKE_PDPA_CONSENT",
            entity_type="DATA_CONSENT",
            entity_id=consent.id,
            after_state={"athlete_id": str(athlete.id), "revoked": True},
        )
    return consent
