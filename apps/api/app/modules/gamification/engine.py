from datetime import date, datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.rbac import CurrentUser, verify_athlete_access
from app.models import (
    AthleteProfile,
    AthleteStreak,
    Notification,
    Organization,
    StreakEvent,
)
from app.modules.communication.ws_manager import ws_manager
from app.modules.gamification.schemas import (
    NudgeResponse,
    RolloverResponse,
    StreakCalendarDay,
    StreakSettingsUpdateRequest,
    StreakStatusResponse,
)

POINTS_MAP: dict[str, int] = {
    "MEAL_LOGGED": 15,
    "TIMING_BONUS": 10,
    "HYDRATION_CHECKIN": 5,
    "RECOVERY_CHECKIN": 5,
    "FEEDBACK_ACKNOWLEDGED": 5,
}
QUALIFIED_DAILY_ACTIONS = {"MEAL_LOGGED", "HYDRATION_CHECKIN", "RECOVERY_CHECKIN"}
TIMING_BONUS_SLOTS = {"PRE_TRAINING", "POST_TRAINING"}
MAX_FREEZE_SHIELDS = 2
THAI_WEEKDAYS = ["จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส.", "อา."]


async def get_org_timezone(session: AsyncSession, org_id: UUID) -> tuple[str, ZoneInfo]:
    org = await session.get(Organization, org_id)
    tz_name = org.timezone if org and org.timezone else "Asia/Bangkok"
    return tz_name, ZoneInfo(tz_name)


async def ensure_streak_row(
    session: AsyncSession, athlete: AthleteProfile
) -> AthleteStreak:
    streak = await session.get(AthleteStreak, athlete.id)
    if streak is None:
        streak = AthleteStreak(
            athlete_id=athlete.id,
            organization_id=athlete.organization_id,
            current_streak_days=0,
            longest_streak_days=0,
            flame_points=0,
            freeze_shields_count=1,
            flame_state="UNLIT",
            today_qualified_actions=0,
        )
        session.add(streak)
        await session.flush()
    return streak


async def _event_exists(
    session: AsyncSession,
    athlete_id: UUID,
    event_type: str,
    ref_entity_id: UUID | None,
) -> bool:
    if ref_entity_id is None:
        return False
    res = await session.execute(
        select(StreakEvent.id).where(
            StreakEvent.athlete_id == athlete_id,
            StreakEvent.event_type == event_type,
            StreakEvent.ref_entity_id == ref_entity_id,
        )
    )
    return res.scalar_one_or_none() is not None


async def _rollover_event_exists(
    session: AsyncSession,
    athlete_id: UUID,
    event_date: date,
) -> bool:
    res = await session.execute(
        select(StreakEvent.id).where(
            StreakEvent.athlete_id == athlete_id,
            StreakEvent.event_date == event_date,
            StreakEvent.event_type.in_(
                ["DIETITIAN_PAUSED", "SHIELD_CONSUMED", "STREAK_RESET"]
            ),
        )
    )
    return res.scalar_one_or_none() is not None


async def record_activity(
    session: AsyncSession,
    athlete_id: UUID,
    event_type: str,
    *,
    ref_entity_id: UUID | None = None,
    occurred_at: datetime | None = None,
    meal_slot: str | None = None,
) -> AthleteStreak | None:
    """Record a gamification event strictly in organizations.timezone (never UTC).

    Idempotent when ref_entity_id is provided. Returns None when gamification_enabled=False.
    """
    athlete = await session.get(AthleteProfile, athlete_id)
    if athlete is None or not athlete.gamification_enabled:
        return None

    _tz_name, org_tz = await get_org_timezone(session, athlete.organization_id)
    now_utc = occurred_at if occurred_at is not None else datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    local_dt = now_utc.astimezone(org_tz)
    local_date = local_dt.date()

    streak = await ensure_streak_row(session, athlete)

    if await _event_exists(session, athlete.id, event_type, ref_entity_id):
        return streak

    points = POINTS_MAP.get(event_type, 0)
    streak.flame_points += points

    # Reset daily action counter when crossing into a new local calendar day
    if streak.last_activity_at is not None:
        last_local = streak.last_activity_at.astimezone(org_tz).date()
        if last_local != local_date:
            streak.today_qualified_actions = 0

    if event_type in QUALIFIED_DAILY_ACTIONS:
        streak.today_qualified_actions += 1
        if (
            streak.today_qualified_actions >= athlete.streak_min_logs_per_day
            and streak.last_qualified_date != local_date
        ):
            yesterday = local_date - timedelta(days=1)
            if streak.last_qualified_date == yesterday or streak.flame_state == "FROZEN":
                streak.current_streak_days += 1
            else:
                streak.current_streak_days = 1

            streak.longest_streak_days = max(
                streak.longest_streak_days, streak.current_streak_days
            )
            streak.last_qualified_date = local_date
            streak.flame_state = (
                "BLAZING" if streak.current_streak_days >= 7 else "IGNITED"
            )

            # Award +1 Freeze Shield every 7 consecutive days (capped at 2)
            if (
                streak.current_streak_days > 0
                and streak.current_streak_days % 7 == 0
                and streak.freeze_shields_count < MAX_FREEZE_SHIELDS
            ):
                streak.freeze_shields_count += 1
                session.add(
                    StreakEvent(
                        organization_id=athlete.organization_id,
                        athlete_id=athlete.id,
                        event_date=local_date,
                        event_type="SHIELD_EARNED",
                        points_delta=0,
                        streak_days_after=streak.current_streak_days,
                    )
                )

    streak.last_activity_at = now_utc
    streak.updated_at = datetime.now(timezone.utc)

    session.add(
        StreakEvent(
            organization_id=athlete.organization_id,
            athlete_id=athlete.id,
            event_date=local_date,
            event_type=event_type,
            points_delta=points,
            streak_days_after=streak.current_streak_days,
            ref_entity_id=ref_entity_id,
        )
    )
    await session.flush()

    # Bonus Timing Spark for PRE_TRAINING / POST_TRAINING meals
    if (
        event_type == "MEAL_LOGGED"
        and meal_slot
        and meal_slot.upper() in TIMING_BONUS_SLOTS
        and not await _event_exists(session, athlete.id, "TIMING_BONUS", ref_entity_id)
    ):
        bonus_pts = POINTS_MAP["TIMING_BONUS"]
        streak.flame_points += bonus_pts
        session.add(
            StreakEvent(
                organization_id=athlete.organization_id,
                athlete_id=athlete.id,
                event_date=local_date,
                event_type="TIMING_BONUS",
                points_delta=bonus_pts,
                streak_days_after=streak.current_streak_days,
                ref_entity_id=ref_entity_id,
            )
        )
        await session.flush()

    await ws_manager.publish_event(
        session,
        athlete.organization_id,
        "streak.updated",
        {
            "athlete_id": str(athlete.id),
            "current_streak_days": streak.current_streak_days,
            "flame_points": streak.flame_points,
            "flame_state": streak.flame_state,
            "freeze_shields_count": streak.freeze_shields_count,
            "today_qualified_actions": streak.today_qualified_actions,
            "points_delta": points,
        },
    )
    return streak


async def evaluate_daily_rollover(
    session: AsyncSession,
    org_id: UUID,
    *,
    now_utc: datetime | None = None,
) -> RolloverResponse:
    """Evaluate AT_RISK (after 20:00 local) and missed-yesterday rollover strictly in org.timezone."""
    _tz_name, org_tz = await get_org_timezone(session, org_id)
    ref_utc = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=timezone.utc)
    local_now = ref_utc.astimezone(org_tz)
    local_today = local_now.date()
    yesterday = local_today - timedelta(days=1)

    res = await session.execute(
        select(AthleteProfile).where(
            AthleteProfile.organization_id == org_id,
            AthleteProfile.care_status != "INACTIVE",
            AthleteProfile.gamification_enabled.is_(True),
        )
    )
    athletes = list(res.scalars().all())

    at_risk_flagged = 0
    shields_consumed = 0
    paused_preserved = 0
    extinguished = 0

    for ath in athletes:
        streak = await ensure_streak_row(session, ath)

        # 1. Check missed yesterday rollover (idempotent per athlete + yesterday)
        missed_yesterday = (
            streak.last_qualified_date is None or streak.last_qualified_date < yesterday
        )
        had_active_streak = streak.current_streak_days > 0 or streak.last_qualified_date is not None
        already_handled = await _rollover_event_exists(session, ath.id, yesterday)

        if missed_yesterday and had_active_streak and not already_handled:
            if streak.paused_until is not None and streak.paused_until >= yesterday:
                streak.flame_state = "FROZEN"
                paused_preserved += 1
                session.add(
                    StreakEvent(
                        organization_id=org_id,
                        athlete_id=ath.id,
                        event_date=yesterday,
                        event_type="DIETITIAN_PAUSED",
                        points_delta=0,
                        streak_days_after=streak.current_streak_days,
                    )
                )
            elif streak.freeze_shields_count > 0:
                streak.freeze_shields_count -= 1
                streak.flame_state = "FROZEN"
                shields_consumed += 1
                session.add(
                    StreakEvent(
                        organization_id=org_id,
                        athlete_id=ath.id,
                        event_date=yesterday,
                        event_type="SHIELD_CONSUMED",
                        points_delta=0,
                        streak_days_after=streak.current_streak_days,
                    )
                )
            else:
                streak.current_streak_days = 0
                streak.flame_state = "EXTINGUISHED"
                extinguished += 1
                session.add(
                    StreakEvent(
                        organization_id=org_id,
                        athlete_id=ath.id,
                        event_date=yesterday,
                        event_type="STREAK_RESET",
                        points_delta=0,
                        streak_days_after=0,
                    )
                )
            streak.today_qualified_actions = 0

        # 2. Check AT_RISK flag at/after 20:00 local time
        if local_now.hour >= 20 and (
            streak.last_qualified_date is None or streak.last_qualified_date < local_today
        ):
            if streak.paused_until is not None and streak.paused_until >= local_today:
                streak.flame_state = "FROZEN"
            elif streak.flame_state not in {"EXTINGUISHED", "FROZEN"}:
                streak.flame_state = "AT_RISK"
                at_risk_flagged += 1
                if ath.user_id is not None:
                    session.add(
                        Notification(
                            organization_id=org_id,
                            recipient_user_id=ath.user_id,
                            severity="AMBER",
                            category="FUELING_FLAME",
                            title="ไฟใกล้ดับวันนี้!",
                            body="บันทึกอาหารหรือน้ำดื่มก่อนเที่ยงคืนเพื่อรักษาเปลวไฟของคุณ",
                            linked_entity_type="ATHLETE_STREAK",
                            linked_entity_id=ath.id,
                        )
                    )

        streak.updated_at = datetime.now(timezone.utc)

    await session.flush()
    return RolloverResponse(
        organization_id=org_id,
        local_date=local_today,
        evaluated_athletes=len(athletes),
        at_risk_flagged=at_risk_flagged,
        shields_consumed=shields_consumed,
        paused_preserved=paused_preserved,
        extinguished=extinguished,
    )


async def get_streak_status(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
) -> StreakStatusResponse:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "profile_core"
    )
    if not athlete.gamification_enabled:
        return StreakStatusResponse(enabled=False, athlete_id=athlete.id)

    tz_name, org_tz = await get_org_timezone(session, athlete.organization_id)
    streak = await ensure_streak_row(session, athlete)
    local_today = datetime.now(timezone.utc).astimezone(org_tz).date()

    # Build 7-day calendar from real StreakEvent records
    start_day = local_today - timedelta(days=6)
    res = await session.execute(
        select(StreakEvent).where(
            StreakEvent.athlete_id == athlete.id,
            StreakEvent.event_date >= start_day,
        )
    )
    events = list(res.scalars().all())
    qualified_dates = {
        e.event_date for e in events if e.event_type in QUALIFIED_DAILY_ACTIONS
    }
    frozen_dates = {
        e.event_date
        for e in events
        if e.event_type in {"SHIELD_CONSUMED", "DIETITIAN_PAUSED"}
    }
    if streak.last_qualified_date:
        qualified_dates.add(streak.last_qualified_date)

    calendar_7d: list[StreakCalendarDay] = []
    for offset in range(6, -1, -1):
        day = local_today - timedelta(days=offset)
        calendar_7d.append(
            StreakCalendarDay(
                date=day,
                label=THAI_WEEKDAYS[day.weekday()],
                qualified=day in qualified_dates,
                frozen=day in frozen_dates,
            )
        )

    return StreakStatusResponse(
        enabled=True,
        athlete_id=athlete.id,
        current_streak_days=streak.current_streak_days,
        longest_streak_days=streak.longest_streak_days,
        flame_points=streak.flame_points,
        freeze_shields_count=streak.freeze_shields_count,
        flame_state=streak.flame_state,  # type: ignore[arg-type]
        today_qualified_actions=streak.today_qualified_actions,
        streak_min_logs_per_day=athlete.streak_min_logs_per_day,
        last_qualified_date=streak.last_qualified_date,
        paused_until=streak.paused_until,
        timezone=tz_name,
        calendar_7d=calendar_7d,
    )


async def update_streak_settings(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    payload: StreakSettingsUpdateRequest,
) -> StreakStatusResponse:
    if current_user.role not in {"SPORTS_DIETITIAN", "ORG_ADMIN"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SPORTS_DIETITIAN or ORG_ADMIN may update gamification settings",
        )
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "profile_core"
    )
    streak = await ensure_streak_row(session, athlete)

    if payload.gamification_enabled is not None:
        athlete.gamification_enabled = payload.gamification_enabled
    if payload.streak_min_logs_per_day is not None:
        athlete.streak_min_logs_per_day = payload.streak_min_logs_per_day
    if payload.clear_pause:
        streak.paused_until = None
    elif payload.paused_until is not None:
        streak.paused_until = payload.paused_until
        streak.flame_state = "FROZEN"

    await session.flush()
    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="UPDATE_GAMIFICATION_SETTINGS",
        entity_type="ATHLETE_PROFILE",
        entity_id=athlete.id,
        after_state={
            "gamification_enabled": athlete.gamification_enabled,
            "streak_min_logs_per_day": athlete.streak_min_logs_per_day,
            "paused_until": streak.paused_until.isoformat() if streak.paused_until else None,
        },
    )
    return await get_streak_status(session, current_user, athlete.id)


async def send_dietitian_nudge(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    message: str,
) -> NudgeResponse:
    if current_user.role != "SPORTS_DIETITIAN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SPORTS_DIETITIAN may send Fueling Flame nudges",
        )
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "profile_core"
    )
    if not athlete.gamification_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Gamification is clinically disabled for this athlete",
        )

    _tz_name, org_tz = await get_org_timezone(session, athlete.organization_id)
    local_today = datetime.now(timezone.utc).astimezone(org_tz).date()

    # Rate-limit: max 1 Dietitian nudge per athlete per local calendar day -> 429
    existing = await session.execute(
        select(StreakEvent.id).where(
            StreakEvent.athlete_id == athlete.id,
            StreakEvent.event_type == "DIETITIAN_NUDGE",
            StreakEvent.event_date == local_today,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="ส่งแรงเติมไฟให้นักกีฬาคนนี้ไปแล้ววันนี้ (จำกัด 1 ครั้ง/วัน)",
        )

    streak = await ensure_streak_row(session, athlete)
    session.add(
        StreakEvent(
            organization_id=athlete.organization_id,
            athlete_id=athlete.id,
            event_date=local_today,
            event_type="DIETITIAN_NUDGE",
            points_delta=0,
            streak_days_after=streak.current_streak_days,
        )
    )
    if athlete.user_id is not None:
        session.add(
            Notification(
                organization_id=athlete.organization_id,
                recipient_user_id=athlete.user_id,
                severity="INFO",
                category="FUELING_FLAME_NUDGE",
                title="กำลังใจจากนักโภชนาการกีฬา",
                body=message,
                linked_entity_type="ATHLETE_STREAK",
                linked_entity_id=athlete.id,
            )
        )
    await session.flush()

    await ws_manager.publish_event(
        session,
        athlete.organization_id,
        "streak.nudge",
        {"athlete_id": str(athlete.id), "message": message, "date": local_today.isoformat()},
    )
    return NudgeResponse(
        athlete_id=athlete.id,
        sent=True,
        event_date=local_today,
        message=message,
    )
