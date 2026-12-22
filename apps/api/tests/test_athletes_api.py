import uuid
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import delete, select

from app.models import AthleteProfile, AuditLog

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
TEAM_BADMINTON_ID = uuid.uuid5(SEED_NS, "team-badminton")


async def _login(client: AsyncClient, email: str) -> dict:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": DEMO_PASS},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_create_athlete_writes_audit_log_and_supports_display_mode_and_anthro(
    api_client: AsyncClient, owner_session
):
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    headers = _auth_header(dietitian["access_token"])
    unique_code = f"ATH-TEST-{uuid.uuid4().hex[:6].upper()}"
    ath_id: uuid.UUID | None = None

    try:
        create_res = await api_client.post(
            "/api/v1/athletes",
            headers=headers,
            json={
                "athlete_code": unique_code,
                "team_id": str(TEAM_BADMINTON_ID),
                "position": "Doubles",
                "date_of_birth": "2006-04-10",
                "biological_sex": "MALE",
                "care_status": "ACTIVE",
                "nutrition_display_mode": "PORTION_BLOCKS",
                "gamification_enabled": True,
                "initial_anthropometry": {
                    "measured_at": "2026-12-20",
                    "height_cm": 178.0,
                    "weight_kg": 70.5,
                    "body_fat_pct": 12.0,
                    "ffm_kg": 62.0,
                    "method": "INBODY",
                },
            },
        )
        assert create_res.status_code == 201, create_res.text
        created = create_res.json()
        ath_id = uuid.UUID(created["id"])
        assert created["athlete_code"] == unique_code
        assert Decimal(created["latest_anthropometry"]["weight_kg"]) == Decimal("70.5")

        # Verify audit_logs entry created
        audit_res = await owner_session.execute(
            select(AuditLog).where(
                AuditLog.entity_id == ath_id,
                AuditLog.action == "CREATE_ATHLETE",
            )
        )
        assert audit_res.scalar_one_or_none() is not None

        # Update display mode
        mode_res = await api_client.patch(
            f"/api/v1/athletes/{ath_id}/display-mode",
            headers=headers,
            json={"nutrition_display_mode": "ADHERENCE_ONLY", "reason": "Test switch"},
        )
        assert mode_res.status_code == 200
        assert mode_res.json()["nutrition_display_mode"] == "ADHERENCE_ONLY"

        # Coach cannot change display mode
        coach = await _login(api_client, "coach@kasem-demo.local")
        coach_mode_res = await api_client.patch(
            f"/api/v1/athletes/{ath_id}/display-mode",
            headers=_auth_header(coach["access_token"]),
            json={"nutrition_display_mode": "FULL_MACROS"},
        )
        assert coach_mode_res.status_code == 403

        # Record & fetch anthropometry
        anthro_res = await api_client.post(
            f"/api/v1/athletes/{ath_id}/anthropometry",
            headers=headers,
            json={
                "measured_at": "2026-12-22",
                "weight_kg": 70.1,
                "ffm_kg": 61.9,
                "method": "INBODY",
            },
        )
        assert anthro_res.status_code == 201
        list_anthro = await api_client.get(
            f"/api/v1/athletes/{ath_id}/anthropometry", headers=headers
        )
        assert list_anthro.status_code == 200
        assert len(list_anthro.json()) == 2
    finally:
        if ath_id is not None:
            await owner_session.execute(
                delete(AuditLog).where(AuditLog.entity_id == ath_id)
            )
            await owner_session.execute(
                delete(AthleteProfile).where(AthleteProfile.id == ath_id)
            )
            await owner_session.commit()


async def test_dietitian_dashboard_overview(api_client: AsyncClient):
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    res = await api_client.get(
        "/api/v1/dashboard/dietitian/overview",
        headers=_auth_header(dietitian["access_token"]),
    )
    assert res.status_code == 200
    data = res.json()
    assert data["kpis"]["total_assigned_athletes"] == 5
    assert len(data["compliance_trend"]) == 7
    assert len(data["athlete_monitoring"]) == 5
    # ATH-2026-002 is seeded with ATTENTION -> appears in Attention Queue
    assert any(
        item["athlete_code"] == "ATH-2026-002" for item in data["attention_queue"]
    )
    # Coach cannot access dietitian overview
    coach = await _login(api_client, "coach@kasem-demo.local")
    coach_res = await api_client.get(
        "/api/v1/dashboard/dietitian/overview",
        headers=_auth_header(coach["access_token"]),
    )
    assert coach_res.status_code == 403
