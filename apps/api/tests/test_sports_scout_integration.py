import uuid

from httpx import AsyncClient
from sqlalchemy import delete

from app.models import AuditLog, IntegrationApiKey, Notification, TrainingSession

DEMO_PASS = "DemoPass!2026"


async def _login(client: AsyncClient, email: str) -> dict:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": DEMO_PASS},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_sports_scout_v2_webhook_auth_idempotency_and_high_eee_alert(
    api_client: AsyncClient, owner_session
):
    admin = await _login(api_client, "admin@kasem-demo.local")
    key_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None
    ext_id = f"scout_v2_match_{uuid.uuid4().hex[:8]}"

    try:
        # 1. Invalid / missing key rejected with 401
        bad_res = await api_client.post(
            "/api/v1/integrations/sports-scout/sessions",
            headers={"X-API-Key": "invalid-key"},
            json={
                "external_session_id": ext_id,
                "athlete_code": "ATH-2026-001",
                "sport": "BADMINTON",
                "session_type": "MATCH",
                "started_at": "2026-12-23T14:00:00+07:00",
                "duration_min": 68,
                "intensity_summary": {"estimated_eee_kcal": 640},
            },
        )
        assert bad_res.status_code == 401

        # 2. Admin creates org-scoped API key
        create_key_res = await api_client.post(
            "/api/v1/integrations/api-keys",
            headers=_hdr(admin["access_token"]),
            json={"name": "Sports Scout v2 CI Test", "source_system": "SPORTS_SCOUT_V2"},
        )
        assert create_key_res.status_code == 201, create_key_res.text
        key_data = create_key_res.json()
        key_id = uuid.UUID(key_data["id"])
        raw_key = key_data["plaintext_key"]

        payload = {
            "external_session_id": ext_id,
            "athlete_code": "ATH-2026-001",
            "sport": "BADMINTON",
            "session_type": "MATCH",
            "started_at": "2026-12-23T14:00:00+07:00",
            "duration_min": 68,
            "intensity_summary": {
                "total_rallies": 94,
                "active_play_min": 29.5,
                "high_intensity_bouts": 38,
                "estimated_eee_kcal": 640,
            },
            "video_analysis_url": "https://scout.internal/matches/20261223_001",
            "key_tags": ["HIGH_LATERAL_LOAD", "3_SET_MATCH"],
        }

        # 3. First ingest creates session and triggers high-EEE Amber alert (640 > 300+300)
        res1 = await api_client.post(
            "/api/v1/integrations/sports-scout/sessions",
            headers={"X-API-Key": raw_key},
            json=payload,
        )
        assert res1.status_code == 200, res1.text
        d1 = res1.json()
        session_id = uuid.UUID(d1["training_session_id"])
        assert d1["action"] == "CREATED"
        assert d1["alert_created"] is True

        # 4. Duplicate ingest is idempotent (UPDATED, same training_session_id)
        res2 = await api_client.post(
            "/api/v1/integrations/sports-scout/sessions",
            headers={"X-API-Key": raw_key},
            json=payload,
        )
        assert res2.status_code == 200
        d2 = res2.json()
        assert d2["action"] == "UPDATED"
        assert d2["training_session_id"] == str(session_id)

        # 5. Revoke key -> subsequent webhook rejected with 401
        del_res = await api_client.delete(
            f"/api/v1/integrations/api-keys/{key_id}",
            headers=_hdr(admin["access_token"]),
        )
        assert del_res.status_code == 204
        res3 = await api_client.post(
            "/api/v1/integrations/sports-scout/sessions",
            headers={"X-API-Key": raw_key},
            json=payload,
        )
        assert res3.status_code == 401
    finally:
        if session_id:
            await owner_session.execute(
                delete(Notification).where(Notification.linked_entity_id == session_id)
            )
            await owner_session.execute(
                delete(TrainingSession).where(TrainingSession.id == session_id)
            )
        if key_id:
            await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == key_id))
            await owner_session.execute(
                delete(IntegrationApiKey).where(IntegrationApiKey.id == key_id)
            )
        await owner_session.commit()


async def _create_scout_key(api_client: AsyncClient, admin_token: str) -> tuple[uuid.UUID, str]:
    res = await api_client.post(
        "/api/v1/integrations/api-keys",
        headers=_hdr(admin_token),
        json={"name": "Sports Scout C-Tests", "source_system": "SPORTS_SCOUT_V2"},
    )
    assert res.status_code == 201, res.text
    d = res.json()
    return uuid.UUID(d["id"]), d["plaintext_key"]


async def _cleanup_scout(
    owner_session,
    *,
    key_id: uuid.UUID | None = None,
    session_ids: list[uuid.UUID] | None = None,
    food_ids: list[uuid.UUID] | None = None,
) -> None:
    for sid in session_ids or []:
        await owner_session.execute(
            delete(Notification).where(Notification.linked_entity_id == sid)
        )
        await owner_session.execute(delete(TrainingSession).where(TrainingSession.id == sid))
    for fid in food_ids or []:
        from app.models import FoodLog

        await owner_session.execute(delete(FoodLog).where(FoodLog.id == fid))
    if key_id:
        await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == key_id))
        await owner_session.execute(
            delete(IntegrationApiKey).where(IntegrationApiKey.id == key_id)
        )
    await owner_session.commit()


async def test_c1_c2_day_total_eee_ea_and_alert_dedup_escalation(
    api_client: AsyncClient, owner_session
):
    from datetime import date
    from decimal import Decimal

    from sqlalchemy import select

    from app.models import FoodLog

    SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
    ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
    ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")  # ffm_kg = 61.6

    admin = await _login(api_client, "admin@kasem-demo.local")
    key_id, raw_key = await _create_scout_key(api_client, admin["access_token"])
    food_id = uuid.uuid4()
    session_ids: list[uuid.UUID] = []
    ext_a = f"scout_c_a_{uuid.uuid4().hex[:8]}"
    ext_b = f"scout_c_b_{uuid.uuid4().hex[:8]}"

    owner_session.add(
        FoodLog(
            id=food_id,
            organization_id=ORG_A_ID,
            athlete_id=ATH_001_ID,
            log_date=date(2026, 11, 15),
            meal_slot="DINNER",
            input_method="DB_SEARCH",
            workflow_status="FEEDBACK_SENT",
            is_clinically_verified=True,
            total_kcal=Decimal("3000.00"),
            total_pro_g=Decimal("120.00"),
            total_cho_g=Decimal("400.00"),
            total_fat_g=Decimal("80.00"),
            total_sodium_mg=Decimal("1200.00"),
        )
    )
    await owner_session.commit()

    payload_a = {
        "external_session_id": ext_a,
        "athlete_code": "ATH-2026-001",
        "sport": "BADMINTON",
        "session_type": "MATCH",
        "started_at": "2026-11-15T10:00:00+07:00",
        "duration_min": 65,
        "intensity_summary": {"estimated_eee_kcal": 640},
    }
    payload_b = {
        "external_session_id": ext_b,
        "athlete_code": "ATH-2026-001",
        "sport": "BADMINTON",
        "session_type": "MATCH",
        "started_at": "2026-11-15T16:00:00+07:00",
        "duration_min": 60,
        "intensity_summary": {"estimated_eee_kcal": 600},
    }

    try:
        # Step 1: session A (640 kcal) -> EA 38.31, AMBER, alert_created=True
        r1 = (
            await api_client.post(
                "/api/v1/integrations/sports-scout/sessions",
                headers={"X-API-Key": raw_key},
                json=payload_a,
            )
        ).json()
        sid_a = uuid.UUID(r1["training_session_id"])
        session_ids.append(sid_a)
        assert r1["action"] == "CREATED"
        assert r1["estimated_eee_kcal"] == 640.0
        assert r1["day_total_eee_kcal"] == 640.0
        assert r1["energy_availability"]["ea_kcal_per_kg_ffm"] == 38.31
        assert r1["alert_created"] is True

        # Step 2: resend session A -> UPDATED, alert_created=False, 1 notification total
        r2 = (
            await api_client.post(
                "/api/v1/integrations/sports-scout/sessions",
                headers={"X-API-Key": raw_key},
                json=payload_a,
            )
        ).json()
        assert r2["action"] == "UPDATED"
        assert r2["alert_created"] is False
        notifs_a2 = (
            await owner_session.execute(
                select(Notification).where(Notification.linked_entity_id == sid_a)
            )
        ).scalars().all()
        assert len(notifs_a2) == 1
        assert notifs_a2[0].severity == "AMBER"

        # Step 3: session B same day (600 kcal) -> day_total_eee=1240, EA=28.57, RED alert
        r3 = (
            await api_client.post(
                "/api/v1/integrations/sports-scout/sessions",
                headers={"X-API-Key": raw_key},
                json=payload_b,
            )
        ).json()
        sid_b = uuid.UUID(r3["training_session_id"])
        session_ids.append(sid_b)
        assert r3["day_total_eee_kcal"] == 1240.0
        assert r3["energy_availability"]["ea_kcal_per_kg_ffm"] == 28.57
        assert r3["alert_created"] is True
        notifs_b = (
            await owner_session.execute(
                select(Notification).where(Notification.linked_entity_id == sid_b)
            )
        ).scalars().all()
        assert len(notifs_b) == 1 and notifs_b[0].severity == "RED"

        # Step 4: resend session A -> escalates AMBER -> RED once
        r4 = (
            await api_client.post(
                "/api/v1/integrations/sports-scout/sessions",
                headers={"X-API-Key": raw_key},
                json=payload_a,
            )
        ).json()
        assert r4["alert_created"] is True
        notifs_a4 = (
            await owner_session.execute(
                select(Notification).where(Notification.linked_entity_id == sid_a)
            )
        ).scalars().all()
        assert sorted(n.severity for n in notifs_a4) == ["AMBER", "RED"]

        # Step 5: resend session A again -> no new alert
        r5 = (
            await api_client.post(
                "/api/v1/integrations/sports-scout/sessions",
                headers={"X-API-Key": raw_key},
                json=payload_a,
            )
        ).json()
        assert r5["alert_created"] is False
        notifs_a5 = (
            await owner_session.execute(
                select(Notification).where(Notification.linked_entity_id == sid_a)
            )
        ).scalars().all()
        assert len(notifs_a5) == 2
    finally:
        await _cleanup_scout(owner_session, key_id=key_id, session_ids=session_ids, food_ids=[food_id])


async def test_c3_org_timezone_and_aware_datetime_required(
    api_client: AsyncClient, owner_session
):
    admin = await _login(api_client, "admin@kasem-demo.local")
    key_id, raw_key = await _create_scout_key(api_client, admin["access_token"])
    session_ids: list[uuid.UUID] = []

    try:
        # 2026-11-15T18:30:00Z = 2026-11-16 01:30 Asia/Bangkok
        r_utc = await api_client.post(
            "/api/v1/integrations/sports-scout/sessions",
            headers={"X-API-Key": raw_key},
            json={
                "external_session_id": f"scout_tz_utc_{uuid.uuid4().hex[:8]}",
                "athlete_code": "ATH-2026-001",
                "sport": "BADMINTON",
                "session_type": "MATCH",
                "started_at": "2026-11-15T18:30:00Z",
                "duration_min": 45,
                "intensity_summary": {"estimated_eee_kcal": 300},
            },
        )
        assert r_utc.status_code == 200, r_utc.text
        d_utc = r_utc.json()
        session_ids.append(uuid.UUID(d_utc["training_session_id"]))
        assert d_utc["session_date"] == "2026-11-16"

        # 2026-11-15T14:00:00+07:00 stays 2026-11-15
        r_bkk = await api_client.post(
            "/api/v1/integrations/sports-scout/sessions",
            headers={"X-API-Key": raw_key},
            json={
                "external_session_id": f"scout_tz_bkk_{uuid.uuid4().hex[:8]}",
                "athlete_code": "ATH-2026-001",
                "sport": "BADMINTON",
                "session_type": "MATCH",
                "started_at": "2026-11-15T14:00:00+07:00",
                "duration_min": 45,
                "intensity_summary": {"estimated_eee_kcal": 300},
            },
        )
        assert r_bkk.status_code == 200, r_bkk.text
        d_bkk = r_bkk.json()
        session_ids.append(uuid.UUID(d_bkk["training_session_id"]))
        assert d_bkk["session_date"] == "2026-11-15"

        # Naive datetime without offset -> 422
        r_naive = await api_client.post(
            "/api/v1/integrations/sports-scout/sessions",
            headers={"X-API-Key": raw_key},
            json={
                "external_session_id": f"scout_tz_naive_{uuid.uuid4().hex[:8]}",
                "athlete_code": "ATH-2026-001",
                "sport": "BADMINTON",
                "session_type": "MATCH",
                "started_at": "2026-11-15T14:00:00",
                "duration_min": 45,
                "intensity_summary": {"estimated_eee_kcal": 300},
            },
        )
        assert r_naive.status_code == 422, r_naive.text
    finally:
        await _cleanup_scout(owner_session, key_id=key_id, session_ids=session_ids)


async def test_c4_concurrent_webhook_ingest_is_serialized_and_idempotent(
    api_client: AsyncClient, owner_session
):
    import asyncio

    from sqlalchemy import select

    admin = await _login(api_client, "admin@kasem-demo.local")
    key_id, raw_key = await _create_scout_key(api_client, admin["access_token"])
    ext_id = f"scout_conc_{uuid.uuid4().hex[:8]}"
    session_ids: list[uuid.UUID] = []

    payload = {
        "external_session_id": ext_id,
        "athlete_code": "ATH-2026-001",
        "sport": "BADMINTON",
        "session_type": "MATCH",
        "started_at": "2026-11-15T12:00:00+07:00",
        "duration_min": 65,
        "intensity_summary": {"estimated_eee_kcal": 640},
    }

    try:
        r1, r2 = await asyncio.gather(
            api_client.post(
                "/api/v1/integrations/sports-scout/sessions",
                headers={"X-API-Key": raw_key},
                json=payload,
            ),
            api_client.post(
                "/api/v1/integrations/sports-scout/sessions",
                headers={"X-API-Key": raw_key},
                json=payload,
            ),
        )
        assert r1.status_code == 200, r1.text
        assert r2.status_code == 200, r2.text

        rows = (
            await owner_session.execute(
                select(TrainingSession).where(TrainingSession.external_ref_id == ext_id)
            )
        ).scalars().all()
        session_ids = [r.id for r in rows]
        assert len(rows) == 1

        notifs = (
            await owner_session.execute(
                select(Notification).where(Notification.linked_entity_id == rows[0].id)
            )
        ).scalars().all()
        assert len(notifs) <= 1
    finally:
        await _cleanup_scout(owner_session, key_id=key_id, session_ids=session_ids)


async def test_concurrent_different_sessions_same_day_count_each_other(
    api_client: AsyncClient, owner_session
):
    import asyncio

    admin = await _login(api_client, "admin@kasem-demo.local")
    key_id, raw_key = await _create_scout_key(api_client, admin["access_token"])
    session_ids: list[uuid.UUID] = []

    async def _post(day: int, hour: int):
        return await api_client.post(
            "/api/v1/integrations/sports-scout/sessions",
            headers={"X-API-Key": raw_key},
            json={
                "external_session_id": f"scout_pair_{uuid.uuid4().hex}",
                "athlete_code": "ATH-2026-001",
                "sport": "BADMINTON",
                "session_type": "MATCH",
                "started_at": f"2026-10-{day:02d}T{hour:02d}:00:00+07:00",
                "duration_min": 60,
                "intensity_summary": {"estimated_eee_kcal": 400},
            },
        )

    try:
        # Several rounds, since the race does not lose on every attempt
        for day in range(1, 9):
            results = await asyncio.gather(_post(day, 9), _post(day, 15))
            for r in results:
                assert r.status_code == 200, r.text
                session_ids.append(uuid.UUID(r.json()["training_session_id"]))
            assert sorted(r.json()["day_total_eee_kcal"] for r in results) == [400.0, 800.0]
    finally:
        await _cleanup_scout(owner_session, key_id=key_id, session_ids=session_ids)
