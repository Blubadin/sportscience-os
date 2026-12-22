import uuid
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import delete

from app.models import HydrationLog, Message, Notification

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")


async def _login(client: AsyncClient, email: str) -> dict:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": DEMO_PASS},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_hydration_flags_dehydration_over_2_percent(
    api_client: AsyncClient, owner_session
):
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    hid: uuid.UUID | None = None
    try:
        # 70.0 -> 68.0 = 2.86% dehydration (> 2.0% alert!)
        res = await api_client.post(
            f"/api/v1/athletes/{ATH_001_ID}/hydration-logs",
            headers=_hdr(athlete["access_token"]),
            json={
                "fluid_ml": 500,
                "sodium_mg": 300,
                "urine_color_score": 5,
                "pre_session_weight_kg": 70.0,
                "post_session_weight_kg": 68.0,
                "session_duration_min": 90,
            },
        )
        assert res.status_code == 201, res.text
        data = res.json()
        hid = uuid.UUID(data["id"])
        assert data["dehydration_alert"] is True
        assert Decimal(data["dehydration_pct"]) == Decimal("2.86")
        # Sweat rate = (2.0 + 0.5) / 1.5 = 1.67 L/hr
        assert Decimal(data["calculated_sweat_rate_l_hr"]) == Decimal("1.67")
        # Rehydration target = 2.0 * 1000 * 1.25 = 2500 ml
        assert data["rehydration_target_ml"] == 2500

        list_res = await api_client.get(
            f"/api/v1/athletes/{ATH_001_ID}/hydration-logs",
            headers=_hdr(athlete["access_token"]),
        )
        assert list_res.status_code == 200
        assert any(i["id"] == str(hid) for i in list_res.json())
    finally:
        if hid is not None:
            await owner_session.execute(
                delete(Notification).where(Notification.linked_entity_id == hid)
            )
            await owner_session.execute(
                delete(HydrationLog).where(HydrationLog.id == hid)
            )
            await owner_session.commit()


async def test_chat_messages_linked_to_food_log(
    api_client: AsyncClient, owner_session
):
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    msg_id: uuid.UUID | None = None
    fake_log_id = uuid.uuid4()
    try:
        post_res = await api_client.post(
            f"/api/v1/athletes/{ATH_001_ID}/messages",
            headers=_hdr(dietitian["access_token"]),
            json={
                "body": "มื้อเย็นโปรตีนดีมากครับ ดื่มน้ำเพิ่มอีก 250ml",
                "linked_entity_type": "FOOD_LOG",
                "linked_entity_id": str(fake_log_id),
            },
        )
        assert post_res.status_code == 201, post_res.text
        created = post_res.json()
        msg_id = uuid.UUID(created["id"])
        assert created["linked_entity_type"] == "FOOD_LOG"

        get_res = await api_client.get(
            f"/api/v1/athletes/{ATH_001_ID}/messages",
            headers=_hdr(athlete["access_token"]),
        )
        assert get_res.status_code == 200
        assert any(m["id"] == str(msg_id) for m in get_res.json())
    finally:
        if msg_id is not None:
            await owner_session.execute(delete(Message).where(Message.id == msg_id))
            await owner_session.commit()
