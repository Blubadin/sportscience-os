"""Coaches and sports science staff may only reach athletes assigned to them."""

import uuid
from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, update

from app.models import AthleteCareAssignment, FoodLog
from app.modules.communication.ws_manager import ws_manager

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")  # coach consent granted
ROLES = ["coach", "staff"]


async def _hdr(client: AsyncClient, name: str) -> dict[str, str]:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": f"{name}@kasem-demo.local", "password": DEMO_PASS},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture
async def unassign(owner_session):
    """Remove one staff member's assignment to ATH-001 and restore it afterwards."""
    removed: list[dict] = []

    async def _unassign(name: str) -> None:
        row = (
            await owner_session.execute(
                select(AthleteCareAssignment).where(
                    AthleteCareAssignment.athlete_id == ATH_001_ID,
                    AthleteCareAssignment.staff_user_id == uuid.uuid5(SEED_NS, f"user-{name}-a"),
                )
            )
        ).scalar_one()
        removed.append(
            {c.name: getattr(row, c.name) for c in AthleteCareAssignment.__table__.columns}
        )
        await owner_session.delete(row)
        await owner_session.commit()

    yield _unassign
    for values in removed:
        owner_session.add(AthleteCareAssignment(**values))
    await owner_session.commit()


@pytest.mark.parametrize("name", ROLES)
async def test_unassigned_staff_denied_everywhere(
    api_client: AsyncClient, owner_session, unassign, name: str
):
    headers = await _hdr(api_client, name)
    base = f"/api/v1/athletes/{ATH_001_ID}"
    paths = [
        "profile",
        "anthropometry",
        "nutrition-summary",
        "messages",
        "consents",
        "training-sessions",
        "performance-tests",
        "recovery-logs",
        "cross-module-overview",
        "streak",
    ]
    for path in paths:
        res = await api_client.get(f"{base}/{path}", headers=headers)
        assert res.status_code == 200, (path, res.text)

    await unassign(name)
    for path in paths:
        res = await api_client.get(f"{base}/{path}", headers=headers)
        assert res.status_code == 403, (path, res.text)
    res = await api_client.post(f"{base}/messages", headers=headers, json={"body": "hi"})
    assert res.status_code == 403

    listed = (await api_client.get("/api/v1/athletes", headers=headers)).json()
    codes = {a["athlete_code"] for a in listed}
    assert "ATH-2026-001" not in codes
    assert "ATH-2026-002" in codes


@pytest.mark.parametrize("name", ROLES)
async def test_unassigned_staff_gets_no_ws_events(owner_session, unassign, name: str):
    class Socket:
        sent = 0

        async def accept(self):
            pass

        async def send_text(self, text):
            self.sent += 1

    sock = Socket()
    org = str(ORG_A_ID)
    await ws_manager.connect(org, sock, uuid.uuid5(SEED_NS, f"user-{name}-a"))
    event = (ORG_A_ID, "message.created", {"athlete_id": str(ATH_001_ID), "body": "x"})
    try:
        await ws_manager.publish_event(owner_session, *event)
        assert sock.sent == 1
        await unassign(name)
        await ws_manager.publish_event(owner_session, *event)
        assert sock.sent == 1
    finally:
        ws_manager.disconnect(org, sock)


@pytest.mark.parametrize("name", ROLES)
async def test_assignment_can_withhold_nutrition_summary(
    api_client: AsyncClient, owner_session, name: str
):
    headers = await _hdr(api_client, name)
    where = (
        AthleteCareAssignment.athlete_id == ATH_001_ID,
        AthleteCareAssignment.staff_user_id == uuid.uuid5(SEED_NS, f"user-{name}-a"),
    )
    await owner_session.execute(
        update(AthleteCareAssignment).where(*where).values(can_view_nutrition_summary=False)
    )
    await owner_session.commit()
    try:
        base = f"/api/v1/athletes/{ATH_001_ID}"
        res = await api_client.get(f"{base}/nutrition-summary", headers=headers)
        assert res.status_code == 403
        overview = await api_client.get(f"{base}/cross-module-overview", headers=headers)
        assert overview.status_code == 200
        assert overview.json()["nutrition_visibility"] == "HIDDEN"
    finally:
        await owner_session.execute(
            update(AthleteCareAssignment).where(*where).values(can_view_nutrition_summary=True)
        )
        await owner_session.commit()


async def test_dashboard_counts_only_assigned_athletes(
    api_client: AsyncClient, owner_session, unassign
):
    headers = await _hdr(api_client, "staff")
    log_id = uuid.uuid4()
    owner_session.add(
        FoodLog(
            id=log_id,
            organization_id=ORG_A_ID,
            athlete_id=ATH_001_ID,
            log_date=date.today(),
            meal_slot="LUNCH",
            input_method="DB_SEARCH",
            workflow_status="DIETITIAN_REVIEW",
        )
    )
    await owner_session.commit()
    url = "/api/v1/dashboard/dietitian/overview"
    try:
        before = (await api_client.get(url, headers=headers)).json()
        await unassign("staff")
        after = (await api_client.get(url, headers=headers)).json()
        assert before["kpis"]["total_assigned_athletes"] == 5
        assert after["kpis"]["total_assigned_athletes"] == 4
        assert (
            after["kpis"]["pending_review_queue"]
            == before["kpis"]["pending_review_queue"] - 1
        )
        assert after["compliance_trend"][-1]["cho_pct"] < before["compliance_trend"][-1]["cho_pct"]
        assert all(r["athlete_id"] != str(ATH_001_ID) for r in after["athlete_monitoring"])
    finally:
        await owner_session.execute(delete(FoodLog).where(FoodLog.id == log_id))
        await owner_session.commit()
