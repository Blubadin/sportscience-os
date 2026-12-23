import uuid
from datetime import date, datetime, timedelta, timezone

from httpx import AsyncClient
from sqlalchemy import delete

from app.models import (
    AthleteProfile,
    AthleteStreak,
    AuditLog,
    Notification,
    StreakEvent,
)
from app.modules.gamification.engine import evaluate_daily_rollover, record_activity

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
ATH_003_ID = uuid.uuid5(SEED_NS, "ath-003")  # gamification_enabled = False


async def _login(client: AsyncClient, email: str) -> dict:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": DEMO_PASS},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _make_temp_athlete(owner_session, *, gamification_enabled: bool = True) -> AthleteProfile:
    ath = AthleteProfile(
        id=uuid.uuid4(),
        organization_id=ORG_A_ID,
        athlete_code=f"ATH-FLM-{uuid.uuid4().hex[:6].upper()}",
        date_of_birth=date(2005, 6, 1),
        biological_sex="MALE",
        care_status="ACTIVE",
        gamification_enabled=gamification_enabled,
        streak_min_logs_per_day=2,
        primary_dietitian_id=uuid.uuid5(SEED_NS, "user-dietitian-a"),
    )
    owner_session.add(ath)
    await owner_session.commit()
    return ath


async def _cleanup_athlete(owner_session, ath_id: uuid.UUID) -> None:
    await owner_session.execute(
        delete(Notification).where(Notification.linked_entity_id == ath_id)
    )
    await owner_session.execute(delete(StreakEvent).where(StreakEvent.athlete_id == ath_id))
    await owner_session.execute(delete(AthleteStreak).where(AthleteStreak.athlete_id == ath_id))
    await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == ath_id))
    await owner_session.execute(delete(AthleteProfile).where(AthleteProfile.id == ath_id))
    await owner_session.commit()


async def test_two_meals_same_bangkok_day_ignites_flame_and_idempotent(owner_session):
    ath = await _make_temp_athlete(owner_session)
    try:
        log1 = uuid.uuid4()
        log2 = uuid.uuid4()
        # 23:30 Asia/Bangkok on 2026-12-10 == 16:30 UTC on 2026-12-10 (NOT Dec 11!)
        ts_bkk_late = datetime(2026, 12, 10, 16, 30, tzinfo=timezone.utc)
        ts_bkk_earlier = datetime(2026, 12, 10, 5, 0, tzinfo=timezone.utc)

        s1 = await record_activity(
            owner_session, ath.id, "MEAL_LOGGED", ref_entity_id=log1, occurred_at=ts_bkk_earlier, meal_slot="PRE_TRAINING"
        )
        assert s1 is not None
        assert s1.today_qualified_actions == 1
        assert s1.current_streak_days == 0
        # 15 MEAL_LOGGED + 10 TIMING_BONUS = 25
        assert s1.flame_points == 25

        # Duplicate event with same ref_entity_id is idempotent
        s1_dup = await record_activity(
            owner_session, ath.id, "MEAL_LOGGED", ref_entity_id=log1, occurred_at=ts_bkk_earlier, meal_slot="PRE_TRAINING"
        )
        assert s1_dup.today_qualified_actions == 1
        assert s1_dup.flame_points == 25

        # 2nd meal at 23:30 Asia/Bangkok (same Thai day) ignites flame!
        s2 = await record_activity(
            owner_session, ath.id, "MEAL_LOGGED", ref_entity_id=log2, occurred_at=ts_bkk_late
        )
        assert s2.current_streak_days == 1
        assert s2.flame_state == "IGNITED"
        assert s2.last_qualified_date == date(2026, 12, 10)
        assert s2.flame_points == 40
        await owner_session.commit()
    finally:
        await _cleanup_athlete(owner_session, ath.id)


async def test_seven_consecutive_days_blazing_and_shield_cap(owner_session):
    ath = await _make_temp_athlete(owner_session)
    try:
        start_day = date(2026, 12, 1)
        last_streak = None
        for day_idx in range(7):
            d = start_day + timedelta(days=day_idx)
            t1 = datetime(d.year, d.month, d.day, 2, 0, tzinfo=timezone.utc)
            t2 = datetime(d.year, d.month, d.day, 10, 0, tzinfo=timezone.utc)
            await record_activity(owner_session, ath.id, "MEAL_LOGGED", ref_entity_id=uuid.uuid4(), occurred_at=t1)
            last_streak = await record_activity(owner_session, ath.id, "MEAL_LOGGED", ref_entity_id=uuid.uuid4(), occurred_at=t2)
        assert last_streak is not None
        assert last_streak.current_streak_days == 7
        assert last_streak.flame_state == "BLAZING"
        # Starts with 1 shield, earns +1 at day 7 -> 2 (capped at 2)
        assert last_streak.freeze_shields_count == 2
        await owner_session.commit()
    finally:
        await _cleanup_athlete(owner_session, ath.id)


async def test_rollover_shield_pause_and_extinguished(owner_session):
    ath_shield = await _make_temp_athlete(owner_session)
    ath_reset = await _make_temp_athlete(owner_session)
    ath_paused = await _make_temp_athlete(owner_session)
    try:
        # All three qualified on Dec 10 with streak = 3
        q_date = date(2026, 12, 10)
        for ath, shields, paused in [
            (ath_shield, 1, None),
            (ath_reset, 0, None),
            (ath_paused, 1, date(2026, 12, 15)),
        ]:
            owner_session.add(
                AthleteStreak(
                    athlete_id=ath.id,
                    organization_id=ORG_A_ID,
                    current_streak_days=3,
                    longest_streak_days=3,
                    flame_points=90,
                    freeze_shields_count=shields,
                    flame_state="IGNITED",
                    today_qualified_actions=0,
                    last_qualified_date=q_date,
                    paused_until=paused,
                )
            )
        await owner_session.commit()

        # Run rollover on Dec 12 at 08:00 Asia/Bangkok (01:00 UTC) -> missed Dec 11
        rollover_utc = datetime(2026, 12, 12, 1, 0, tzinfo=timezone.utc)
        await evaluate_daily_rollover(owner_session, ORG_A_ID, now_utc=rollover_utc)
        await owner_session.commit()

        s_shield = await owner_session.get(AthleteStreak, ath_shield.id)
        s_reset = await owner_session.get(AthleteStreak, ath_reset.id)
        s_paused = await owner_session.get(AthleteStreak, ath_paused.id)

        assert s_shield.current_streak_days == 3
        assert s_shield.freeze_shields_count == 0
        assert s_shield.flame_state == "FROZEN"

        assert s_reset.current_streak_days == 0
        assert s_reset.flame_state == "EXTINGUISHED"

        assert s_paused.current_streak_days == 3
        assert s_paused.freeze_shields_count == 1  # shield NOT spent
        assert s_paused.flame_state == "FROZEN"
    finally:
        await _cleanup_athlete(owner_session, ath_shield.id)
        await _cleanup_athlete(owner_session, ath_reset.id)
        await _cleanup_athlete(owner_session, ath_paused.id)


async def test_clinical_opt_out_and_nudge_rate_limit(api_client: AsyncClient, owner_session):
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    headers = _hdr(dietitian["access_token"])

    # ATH-2026-003 has gamification_enabled = False
    disabled_res = await api_client.get(
        f"/api/v1/athletes/{ATH_003_ID}/streak", headers=headers
    )
    assert disabled_res.status_code == 200
    assert disabled_res.json()["enabled"] is False

    # Nudge rate limit: 1st succeeds, 2nd on same day returns 429
    ath = await _make_temp_athlete(owner_session)
    try:
        n1 = await api_client.post(
            f"/api/v1/athletes/{ath.id}/streak/nudge",
            headers=headers,
            json={"message": "สู้ๆ ครับวันนี้"},
        )
        assert n1.status_code == 200
        n2 = await api_client.post(
            f"/api/v1/athletes/{ath.id}/streak/nudge",
            headers=headers,
            json={"message": "ส่งซ้ำ"},
        )
        assert n2.status_code == 429
    finally:
        await _cleanup_athlete(owner_session, ath.id)
