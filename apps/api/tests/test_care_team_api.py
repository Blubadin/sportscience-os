"""ORG_ADMIN manages which staff may access an athlete."""

import asyncio
import uuid
from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select

from app.models import AthleteCareAssignment, AthleteProfile, AuditLog, User

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
IDS = {n: uuid.uuid5(SEED_NS, f"user-{n}-a") for n in ("admin", "dietitian", "coach", "staff")}


async def _hdr(client: AsyncClient, email: str) -> dict[str, str]:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASS})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture
async def athlete_id(owner_session):
    """A new athlete with nobody assigned, as when an admin creates one."""
    ath_id = uuid.uuid4()
    owner_session.add(
        AthleteProfile(
            id=ath_id,
            organization_id=ORG_A_ID,
            athlete_code=f"ATH-CARE-{ath_id.hex[:8]}",
            date_of_birth=date(2004, 1, 1),
            biological_sex="FEMALE",
        )
    )
    await owner_session.commit()
    yield ath_id
    await owner_session.rollback()
    await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == ath_id))
    await owner_session.execute(delete(AthleteProfile).where(AthleteProfile.id == ath_id))
    await owner_session.commit()


@pytest.mark.parametrize("name", ["coach", "staff", "dietitian"])
async def test_assign_then_remove_controls_access(
    api_client: AsyncClient, owner_session, athlete_id, name: str
):
    admin = await _hdr(api_client, "admin@kasem-demo.local")
    member = await _hdr(api_client, f"{name}@kasem-demo.local")
    profile = f"/api/v1/athletes/{athlete_id}/profile"
    url = f"/api/v1/athletes/{athlete_id}/care-team/{IDS[name]}"
    # Dietitians are made primary: that field grants access without an assignment row
    body = {"is_primary_dietitian": name == "dietitian"}

    assert (await api_client.get(profile, headers=member)).status_code == 403

    res = await api_client.put(url, headers=admin, json=body)
    assert res.status_code == 200, res.text
    assert [m["staff_user_id"] for m in res.json()] == [str(IDS[name])]
    assert res.json()[0]["is_primary_dietitian"] is (name == "dietitian")
    assert (await api_client.get(profile, headers=member)).status_code == 200

    # Same request again changes nothing and adds no audit entry
    assert (await api_client.put(url, headers=admin, json=body)).json() == res.json()

    removed = await api_client.delete(url, headers=admin)
    assert removed.status_code == 200, removed.text
    assert removed.json() == []
    assert (await api_client.get(profile, headers=member)).status_code == 403
    assert (await api_client.delete(url, headers=admin)).status_code == 404

    actions = (
        await owner_session.execute(
            select(AuditLog.action)
            .where(AuditLog.entity_id == athlete_id)
            .order_by(AuditLog.created_at)
        )
    ).scalars()
    assert actions.all() == ["ASSIGN_CARE_STAFF", "REMOVE_CARE_STAFF"]


async def test_nutrition_summary_can_be_withheld(api_client: AsyncClient, athlete_id):
    admin = await _hdr(api_client, "admin@kasem-demo.local")
    staff = await _hdr(api_client, "staff@kasem-demo.local")
    url = f"/api/v1/athletes/{athlete_id}/care-team/{IDS['staff']}"
    summary = f"/api/v1/athletes/{athlete_id}/nutrition-summary"
    for allowed, expected in ((True, 200), (False, 403), (True, 200)):
        res = await api_client.put(
            url, headers=admin, json={"can_view_nutrition_summary": allowed}
        )
        assert res.status_code == 200, res.text
        assert (await api_client.get(summary, headers=staff)).status_code == expected


async def test_replacing_primary_keeps_previous_dietitian_assigned(
    api_client: AsyncClient, owner_session, athlete_id
):
    admin = await _hdr(api_client, "admin@kasem-demo.local")
    second = uuid.uuid4()
    owner_session.add(
        User(
            id=second,
            organization_id=ORG_A_ID,
            email=f"{second.hex}@kasem-demo.local",
            full_name="Second Dietitian",
            role="SPORTS_DIETITIAN",
            is_active=True,
        )
    )
    await owner_session.commit()
    base = f"/api/v1/athletes/{athlete_id}/care-team"
    try:
        for uid in (IDS["dietitian"], second):
            res = await api_client.put(
                f"{base}/{uid}", headers=admin, json={"is_primary_dietitian": True}
            )
            assert res.status_code == 200, res.text
        primary = {m["staff_user_id"]: m["is_primary_dietitian"] for m in res.json()}
        assert primary == {str(IDS["dietitian"]): False, str(second): True}
        roles = await owner_session.execute(
            select(
                AthleteCareAssignment.staff_user_id, AthleteCareAssignment.assignment_role
            ).where(AthleteCareAssignment.athlete_id == athlete_id)
        )
        assert dict(roles.all()) == {
            IDS["dietitian"]: "SPORTS_DIETITIAN",
            second: "PRIMARY_DIETITIAN",
        }
    finally:
        await owner_session.execute(
            delete(AuditLog).where(AuditLog.entity_id == athlete_id)
        )
        await owner_session.execute(
            delete(AthleteProfile).where(AthleteProfile.id == athlete_id)
        )
        await owner_session.execute(delete(User).where(User.id == second))
        await owner_session.commit()


async def test_invalid_requests_rejected(api_client: AsyncClient, athlete_id):
    admin = await _hdr(api_client, "admin@kasem-demo.local")
    base = f"/api/v1/athletes/{athlete_id}/care-team"
    cases = [
        (IDS["admin"], {}, 422),
        (uuid.uuid5(SEED_NS, "user-athlete-1"), {}, 422),
        (IDS["coach"], {"is_primary_dietitian": True}, 422),
        (IDS["dietitian"], {"can_view_nutrition_summary": False}, 422),
        (uuid.uuid5(SEED_NS, "user-admin-b"), {}, 404),  # another organization
        (uuid.uuid4(), {}, 404),
    ]
    for uid, body, expected in cases:
        res = await api_client.put(f"{base}/{uid}", headers=admin, json=body)
        assert res.status_code == expected, (uid, body, res.text)
    assert (await api_client.get(base, headers=admin)).json() == []


async def test_only_own_org_admin_may_manage(api_client: AsyncClient, athlete_id):
    base = f"/api/v1/athletes/{athlete_id}/care-team"
    member = f"{base}/{IDS['coach']}"
    staff_list = "/api/v1/athletes/care-team/assignable-staff"
    for name in ("dietitian", "coach", "staff", "athlete1"):
        headers = await _hdr(api_client, f"{name}@kasem-demo.local")
        assert (await api_client.get(staff_list, headers=headers)).status_code == 403
        assert (await api_client.get(base, headers=headers)).status_code == 403
        assert (await api_client.put(member, headers=headers, json={})).status_code == 403
        assert (await api_client.delete(member, headers=headers)).status_code == 403

    other = await _hdr(api_client, "admin@isolation-demo.local")
    assert (await api_client.get(staff_list, headers=other)).json() == []
    assert (await api_client.get(base, headers=other)).status_code == 404
    assert (await api_client.put(member, headers=other, json={})).status_code == 404
    assert (await api_client.delete(member, headers=other)).status_code == 404

    admin = await _hdr(api_client, "admin@kasem-demo.local")
    listed = {u["id"] for u in (await api_client.get(staff_list, headers=admin)).json()}
    assert {str(IDS[n]) for n in ("dietitian", "coach", "staff")} <= listed
    assert str(IDS["admin"]) not in listed


async def test_concurrent_assign_is_idempotent(api_client: AsyncClient, athlete_id):
    admin = await _hdr(api_client, "admin@kasem-demo.local")
    url = f"/api/v1/athletes/{athlete_id}/care-team/{IDS['coach']}"
    results = await asyncio.gather(
        *(api_client.put(url, headers=admin, json={}) for _ in range(4))
    )
    assert [r.status_code for r in results] == [200] * 4
    assert len(results[-1].json()) == 1
