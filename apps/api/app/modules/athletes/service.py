from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.rbac import (
    CurrentUser,
    compute_allowed_tabs,
    get_active_consent,
    get_care_assignment,
    verify_athlete_access,
)
from app.models import (
    AthleteAnthropometry,
    AthleteCareAssignment,
    AthleteProfile,
    AthleteStreak,
    FoodLog,
    Team,
    User,
)
from app.modules.athletes.schemas import (
    AnthropometryCreateRequest,
    AnthropometryResponse,
    AthleteCreateRequest,
    AthleteListItem,
    AthleteProfileResponse,
    DetailedFoodLogItem,
    DisplayModeUpdateRequest,
    NutritionSummaryResponse,
)


def _display_name(athlete: AthleteProfile, user_map: dict[UUID, User]) -> str:
    if athlete.user_id and athlete.user_id in user_map:
        return user_map[athlete.user_id].full_name
    suffix = f" ({athlete.position})" if athlete.position else ""
    return f"{athlete.athlete_code}{suffix}"


async def list_athletes(
    session: AsyncSession,
    current_user: CurrentUser,
    *,
    team_id: UUID | None = None,
    care_status: str | None = None,
) -> list[AthleteListItem]:
    query = select(AthleteProfile).where(
        AthleteProfile.organization_id == current_user.organization_id
    )

    if current_user.role == "ATHLETE":
        query = query.where(AthleteProfile.user_id == current_user.id)
    elif current_user.role == "SPORTS_DIETITIAN":
        assigned_ids_subq = select(AthleteCareAssignment.athlete_id).where(
            AthleteCareAssignment.staff_user_id == current_user.id
        )
        query = query.where(
            (AthleteProfile.primary_dietitian_id == current_user.id)
            | (AthleteProfile.id.in_(assigned_ids_subq))
        )

    if team_id is not None:
        query = query.where(AthleteProfile.team_id == team_id)
    if care_status is not None:
        query = query.where(AthleteProfile.care_status == care_status)

    query = query.order_by(AthleteProfile.athlete_code)
    athletes = list((await session.execute(query)).scalars().all())
    if not athletes:
        return []

    teams = {
        t.id: t
        for t in (
            await session.execute(
                select(Team).where(Team.organization_id == current_user.organization_id)
            )
        )
        .scalars()
        .all()
    }
    users = {
        u.id: u
        for u in (
            await session.execute(
                select(User).where(User.organization_id == current_user.organization_id)
            )
        )
        .scalars()
        .all()
    }
    streaks = {
        s.athlete_id: s
        for s in (
            await session.execute(
                select(AthleteStreak).where(
                    AthleteStreak.organization_id == current_user.organization_id
                )
            )
        )
        .scalars()
        .all()
    }

    items: list[AthleteListItem] = []
    for ath in athletes:
        anthro_res = await session.execute(
            select(AthleteAnthropometry)
            .where(AthleteAnthropometry.athlete_id == ath.id)
            .order_by(desc(AthleteAnthropometry.measured_at))
            .limit(1)
        )
        latest = anthro_res.scalar_one_or_none()
        team = teams.get(ath.team_id) if ath.team_id else None
        dietitian = users.get(ath.primary_dietitian_id) if ath.primary_dietitian_id else None
        streak = streaks.get(ath.id)

        items.append(
            AthleteListItem(
                id=ath.id,
                athlete_code=ath.athlete_code,
                display_name=_display_name(ath, users),
                team_id=ath.team_id,
                team_name=team.name if team else None,
                sport_type=team.sport_type if team else None,
                position=ath.position,
                care_status=ath.care_status,
                nutrition_display_mode=ath.nutrition_display_mode,
                gamification_enabled=ath.gamification_enabled,
                latest_weight_kg=latest.weight_kg if latest else None,
                latest_measured_at=latest.measured_at if latest else None,
                primary_dietitian_name=dietitian.full_name if dietitian else None,
                current_streak_days=(
                    streak.current_streak_days
                    if streak and ath.gamification_enabled
                    else None
                ),
                flame_state=(
                    streak.flame_state if streak and ath.gamification_enabled else None
                ),
            )
        )
    return items


async def create_athlete(
    session: AsyncSession,
    current_user: CurrentUser,
    payload: AthleteCreateRequest,
) -> AthleteProfileResponse:
    existing = await session.execute(
        select(AthleteProfile).where(
            AthleteProfile.organization_id == current_user.organization_id,
            AthleteProfile.athlete_code == payload.athlete_code.strip(),
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Athlete code '{payload.athlete_code}' already exists in this organization",
        )

    if payload.team_id is not None:
        team = await session.get(Team, payload.team_id)
        if team is None or team.organization_id != current_user.organization_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Team not found",
            )

    primary_dietitian_id = (
        current_user.id if current_user.role == "SPORTS_DIETITIAN" else None
    )

    athlete = AthleteProfile(
        organization_id=current_user.organization_id,
        athlete_code=payload.athlete_code.strip(),
        team_id=payload.team_id,
        position=payload.position,
        date_of_birth=payload.date_of_birth,
        biological_sex=payload.biological_sex,
        care_status=payload.care_status,
        nutrition_display_mode=payload.nutrition_display_mode,
        gamification_enabled=payload.gamification_enabled,
        dietary_restrictions=payload.dietary_restrictions,
        allergies=payload.allergies,
        primary_dietitian_id=primary_dietitian_id,
    )
    session.add(athlete)
    await session.flush()

    if payload.initial_anthropometry is not None:
        anthro = AthleteAnthropometry(
            organization_id=current_user.organization_id,
            athlete_id=athlete.id,
            measured_at=payload.initial_anthropometry.measured_at,
            height_cm=payload.initial_anthropometry.height_cm,
            weight_kg=payload.initial_anthropometry.weight_kg,
            body_fat_pct=payload.initial_anthropometry.body_fat_pct,
            ffm_kg=payload.initial_anthropometry.ffm_kg,
            muscle_mass_kg=payload.initial_anthropometry.muscle_mass_kg,
            method=payload.initial_anthropometry.method,
            recorded_by=current_user.id,
        )
        session.add(anthro)

    if current_user.role == "SPORTS_DIETITIAN":
        session.add(
            AthleteCareAssignment(
                organization_id=current_user.organization_id,
                athlete_id=athlete.id,
                staff_user_id=current_user.id,
                assignment_role="PRIMARY_DIETITIAN",
                can_view_detailed_food_logs=True,
                can_view_nutrition_summary=True,
            )
        )

    session.add(
        AthleteStreak(
            athlete_id=athlete.id,
            organization_id=current_user.organization_id,
            current_streak_days=0,
            longest_streak_days=0,
            flame_points=0,
            freeze_shields_count=1,
            flame_state="UNLIT",
            today_qualified_actions=0,
        )
    )
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="CREATE_ATHLETE",
        entity_type="ATHLETE_PROFILE",
        entity_id=athlete.id,
        after_state={
            "athlete_code": athlete.athlete_code,
            "team_id": str(athlete.team_id) if athlete.team_id else None,
            "care_status": athlete.care_status,
            "nutrition_display_mode": athlete.nutrition_display_mode,
        },
    )

    return await get_athlete_profile(session, current_user, athlete.id)


async def get_athlete_profile(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
) -> AthleteProfileResponse:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "profile_core"
    )

    consent = await get_active_consent(session, athlete.id)
    has_coach_consent = bool(
        consent and consent.share_nutrition_summary_with_coach
    )
    assignment = await get_care_assignment(session, athlete.id, current_user.id)
    is_assigned = assignment is not None or athlete.primary_dietitian_id == current_user.id
    is_own = athlete.user_id == current_user.id

    allowed_tabs = compute_allowed_tabs(
        current_user.role,
        has_nutrition_summary_consent=has_coach_consent,
        is_assigned=is_assigned,
        is_own_athlete=is_own,
    )

    team = await session.get(Team, athlete.team_id) if athlete.team_id else None
    users: dict[UUID, User] = {}
    for uid in [athlete.user_id, athlete.primary_dietitian_id]:
        if uid:
            u = await session.get(User, uid)
            if u:
                users[uid] = u

    latest_res = await session.execute(
        select(AthleteAnthropometry)
        .where(AthleteAnthropometry.athlete_id == athlete.id)
        .order_by(desc(AthleteAnthropometry.measured_at))
        .limit(1)
    )
    latest_anthro = latest_res.scalar_one_or_none()

    streak_data: dict | None = None
    if athlete.gamification_enabled:
        streak = await session.get(AthleteStreak, athlete.id)
        if streak:
            streak_data = {
                "enabled": True,
                "current_streak_days": streak.current_streak_days,
                "longest_streak_days": streak.longest_streak_days,
                "flame_points": streak.flame_points,
                "freeze_shields_count": streak.freeze_shields_count,
                "flame_state": streak.flame_state,
                "paused_until": (
                    streak.paused_until.isoformat() if streak.paused_until else None
                ),
            }
    else:
        streak_data = {"enabled": False}

    privacy_notice = None
    if current_user.role == "SC_COACH":
        privacy_notice = (
            "แสดงเฉพาะสรุปความพร้อมด้านโภชนาการตาม PDPA Consent (ซ่อนรายการอาหารละเอียด)"
            if has_coach_consent
            else "นักกีฬายังไม่ได้ยินยอมให้แชร์สรุปโภชนาการกับโค้ช (PDPA Section 26)"
        )
    elif current_user.role == "ORG_ADMIN":
        privacy_notice = "ผู้ดูแลระบบเข้าถึงได้เฉพาะข้อมูลจัดการองค์กรและ Audit Log"

    dietitian = (
        users.get(athlete.primary_dietitian_id)
        if athlete.primary_dietitian_id
        else None
    )

    return AthleteProfileResponse(
        id=athlete.id,
        athlete_code=athlete.athlete_code,
        display_name=_display_name(athlete, users),
        team_id=athlete.team_id,
        team_name=team.name if team else None,
        sport_type=team.sport_type if team else None,
        position=athlete.position,
        date_of_birth=athlete.date_of_birth,
        biological_sex=athlete.biological_sex,
        care_status=athlete.care_status,
        nutrition_display_mode=athlete.nutrition_display_mode,
        gamification_enabled=athlete.gamification_enabled,
        streak_min_logs_per_day=athlete.streak_min_logs_per_day,
        dietary_restrictions=list(athlete.dietary_restrictions or []),
        allergies=list(athlete.allergies or []),
        primary_dietitian_id=athlete.primary_dietitian_id,
        primary_dietitian_name=dietitian.full_name if dietitian else None,
        latest_anthropometry=(
            AnthropometryResponse.model_validate(latest_anthro)
            if latest_anthro
            else None
        ),
        has_active_coach_consent=has_coach_consent,
        allowed_tabs=allowed_tabs,
        streak=streak_data,
        privacy_notice=privacy_notice,
    )


async def update_display_mode(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    payload: DisplayModeUpdateRequest,
) -> AthleteProfileResponse:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "display_mode"
    )
    previous = athlete.nutrition_display_mode
    athlete.nutrition_display_mode = payload.nutrition_display_mode
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="UPDATE_DISPLAY_MODE",
        entity_type="ATHLETE_PROFILE",
        entity_id=athlete.id,
        before_state={"nutrition_display_mode": previous},
        after_state={"nutrition_display_mode": payload.nutrition_display_mode},
        reason=payload.reason,
    )
    return await get_athlete_profile(session, current_user, athlete.id)


async def list_anthropometry(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
) -> list[AnthropometryResponse]:
    await verify_athlete_access(session, current_user, athlete_id, "anthropometry")
    res = await session.execute(
        select(AthleteAnthropometry)
        .where(AthleteAnthropometry.athlete_id == athlete_id)
        .order_by(desc(AthleteAnthropometry.measured_at))
    )
    return [AnthropometryResponse.model_validate(r) for r in res.scalars().all()]


async def add_anthropometry(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    payload: AnthropometryCreateRequest,
) -> AnthropometryResponse:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "anthropometry"
    )
    record = AthleteAnthropometry(
        organization_id=current_user.organization_id,
        athlete_id=athlete.id,
        measured_at=payload.measured_at,
        height_cm=payload.height_cm,
        weight_kg=payload.weight_kg,
        body_fat_pct=payload.body_fat_pct,
        ffm_kg=payload.ffm_kg,
        muscle_mass_kg=payload.muscle_mass_kg,
        method=payload.method,
        recorded_by=current_user.id,
    )
    session.add(record)
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="RECORD_ANTHROPOMETRY",
        entity_type="ATHLETE_ANTHROPOMETRY",
        entity_id=record.id,
        after_state={
            "athlete_id": str(athlete.id),
            "measured_at": payload.measured_at.isoformat(),
            "weight_kg": str(payload.weight_kg),
            "ffm_kg": str(payload.ffm_kg) if payload.ffm_kg is not None else None,
        },
    )
    return AnthropometryResponse.model_validate(record)


async def get_detailed_food_logs(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
) -> list[DetailedFoodLogItem]:
    """Protected endpoint enforcing scope='detailed_food_logs' (SC_COACH receives 403)."""
    await verify_athlete_access(
        session, current_user, athlete_id, "detailed_food_logs"
    )
    res = await session.execute(
        select(FoodLog)
        .where(FoodLog.athlete_id == athlete_id)
        .order_by(desc(FoodLog.logged_at))
        .limit(50)
    )
    return [DetailedFoodLogItem.model_validate(r) for r in res.scalars().all()]


async def get_nutrition_summary(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
) -> NutritionSummaryResponse:
    """Protected endpoint enforcing scope='nutrition_summary' (PDPA consent gated for SC_COACH)."""
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "nutrition_summary"
    )
    consent = await get_active_consent(session, athlete.id)
    return NutritionSummaryResponse(
        athlete_id=athlete.id,
        athlete_code=athlete.athlete_code,
        readiness_flag="ON_TRACK" if athlete.care_status == "ACTIVE" else "ATTENTION",
        energy_availability_status="PENDING_LOGS",
        consent_active=bool(consent and consent.share_nutrition_summary_with_coach),
        note="สรุปความพร้อมด้านโภชนาการ (ข้อมูลอาหารรายมื้อถูกซ่อนตาม Privacy Wall)",
    )
