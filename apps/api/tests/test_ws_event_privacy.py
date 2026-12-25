"""WebSocket events must reach only users allowed to see that athlete's data."""

import json
import uuid
from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, update

from app.models import (
    AuditLog,
    FoodLog,
    IntegrationApiKey,
    Message,
    Notification,
    TrainingSession,
    User,
)
from app.modules.communication.ws_manager import ws_manager

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
ATH_002_ID = uuid.uuid5(SEED_NS, "ath-002")  # no linked athlete user
RICE_ID = uuid.uuid5(SEED_NS, "food-rice-jasmine-cooked")
USER_IDS = {
    "admin": uuid.uuid5(SEED_NS, "user-admin-a"),
    "dietitian": uuid.uuid5(SEED_NS, "user-dietitian-a"),
    "coach": uuid.uuid5(SEED_NS, "user-coach-a"),
    "staff": uuid.uuid5(SEED_NS, "user-staff-a"),
    "athlete1": uuid.uuid5(SEED_NS, "user-athlete-1"),
}


class FakeSocket:
    def __init__(self) -> None:
        self.events: list[dict] = []

    async def accept(self) -> None:
        pass

    async def send_text(self, text: str) -> None:
        self.events.append(json.loads(text))

    @property
    def types(self) -> list[str]:
        return [e["type"] for e in self.events]


@pytest.fixture
async def sockets():
    socks = {name: FakeSocket() for name in USER_IDS}
    for name, sock in socks.items():
        await ws_manager.connect(str(ORG_A_ID), sock, USER_IDS[name])
    yield socks
    for sock in socks.values():
        ws_manager.disconnect(str(ORG_A_ID), sock)


async def _hdr(client: AsyncClient, email: str) -> dict[str, str]:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASS})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def test_food_log_feedback_not_sent_to_other_athletes_or_admin(
    api_client: AsyncClient, owner_session, sockets
):
    dietitian = await _hdr(api_client, "dietitian@kasem-demo.local")
    log_id = uuid.uuid4()
    owner_session.add(
        FoodLog(
            id=log_id,
            organization_id=ORG_A_ID,
            athlete_id=ATH_002_ID,
            log_date=date.today(),
            meal_slot="LUNCH",
            input_method="DB_SEARCH",
            workflow_status="DIETITIAN_REVIEW",
        )
    )
    await owner_session.commit()
    try:
        res = await api_client.post(
            f"/api/v1/food-logs/{log_id}/verify",
            headers=dietitian,
            json={
                "verified_items": [{"food_item_id": str(RICE_ID), "portion_g": 180}],
                "feedback_note": "private feedback",
            },
        )
        assert res.status_code == 200, res.text

        assert sockets["dietitian"].types == ["food_log.status_changed", "message.created"]
        assert sockets["dietitian"].events[1]["payload"]["body"] == "private feedback"
        assert sockets["athlete1"].events == []
        assert sockets["admin"].events == []
        # Coach and staff may read chat (docs/01 RBAC matrix) but not detailed food logs
        assert sockets["coach"].types == ["message.created"]
        assert sockets["staff"].types == ["message.created"]
    finally:
        await owner_session.execute(delete(Message).where(Message.linked_entity_id == log_id))
        await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == log_id))
        await owner_session.execute(delete(FoodLog).where(FoodLog.id == log_id))
        await owner_session.commit()


async def test_deactivated_user_stops_receiving_on_open_socket(
    api_client: AsyncClient, owner_session, sockets
):
    dietitian = await _hdr(api_client, "dietitian@kasem-demo.local")
    message_id: uuid.UUID | None = None
    await owner_session.execute(
        update(User).where(User.id == USER_IDS["coach"]).values(is_active=False)
    )
    await owner_session.commit()
    try:
        res = await api_client.post(
            f"/api/v1/athletes/{ATH_002_ID}/messages", headers=dietitian, json={"body": "hello"}
        )
        assert res.status_code == 201, res.text
        message_id = uuid.UUID(res.json()["id"])
        assert sockets["coach"].events == []
        assert sockets["staff"].types == ["message.created"]
    finally:
        await owner_session.execute(
            update(User).where(User.id == USER_IDS["coach"]).values(is_active=True)
        )
        if message_id:
            await owner_session.execute(delete(Message).where(Message.id == message_id))
        await owner_session.commit()


async def test_scout_alert_goes_only_to_primary_dietitian(
    api_client: AsyncClient, owner_session, sockets
):
    admin = await _hdr(api_client, "admin@kasem-demo.local")
    key = (
        await api_client.post(
            "/api/v1/integrations/api-keys",
            headers=admin,
            json={"name": "WS privacy test", "source_system": "SPORTS_SCOUT_V2"},
        )
    ).json()
    session_id: uuid.UUID | None = None
    try:
        res = await api_client.post(
            "/api/v1/integrations/sports-scout/sessions",
            headers={"X-API-Key": key["plaintext_key"]},
            json={
                "external_session_id": f"ws_{uuid.uuid4().hex}",
                "athlete_code": "ATH-2026-001",
                "sport": "BADMINTON",
                "session_type": "MATCH",
                "started_at": "2026-11-20T10:00:00+07:00",
                "duration_min": 60,
                "intensity_summary": {"estimated_eee_kcal": 900},
            },
        )
        assert res.status_code == 200, res.text
        session_id = uuid.UUID(res.json()["training_session_id"])
        assert res.json()["alert_created"] is True
        assert sockets["dietitian"].types == ["attention.alert_created"]
        for name in ("athlete1", "coach", "staff", "admin"):
            assert sockets[name].events == [], name
    finally:
        if session_id:
            await owner_session.execute(
                delete(Notification).where(Notification.linked_entity_id == session_id)
            )
            await owner_session.execute(
                delete(TrainingSession).where(TrainingSession.id == session_id)
            )
        key_id = uuid.UUID(key["id"])
        await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == key_id))
        await owner_session.execute(
            delete(IntegrationApiKey).where(IntegrationApiKey.id == key_id)
        )
        await owner_session.commit()


async def test_event_type_without_scope_is_rejected(app_session, sockets):
    with pytest.raises(KeyError):
        await ws_manager.publish_event(
            app_session, ORG_A_ID, "unmapped.event", {"athlete_id": str(ATH_002_ID)}
        )
    assert all(s.events == [] for s in sockets.values())
