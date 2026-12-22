import uuid

import pytest
from httpx import AsyncClient

SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")  # Linked to athlete1, coach consent ON initially
ATH_002_ID = uuid.uuid5(SEED_NS, "ath-002")  # Coach consent OFF initially

DEMO_PASS = "DemoPass!2026"
ROLE_EMAILS = {
    "ORG_ADMIN": "admin@kasem-demo.local",
    "SPORTS_DIETITIAN": "dietitian@kasem-demo.local",
    "SC_COACH": "coach@kasem-demo.local",
    "SPORTS_SCIENCE_STAFF": "staff@kasem-demo.local",
    "ATHLETE": "athlete1@kasem-demo.local",
}


async def _login(client: AsyncClient, email: str) -> dict:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": DEMO_PASS},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("expected_role,email", list(ROLE_EMAILS.items()))
async def test_login_and_me_for_all_5_roles(
    api_client: AsyncClient, expected_role: str, email: str
):
    tokens = await _login(api_client, email)
    assert tokens["token_type"] == "bearer"
    assert tokens["user"]["role"] == expected_role

    me_res = await api_client.get(
        "/api/v1/auth/me", headers=_auth_header(tokens["access_token"])
    )
    assert me_res.status_code == 200
    assert me_res.json()["role"] == expected_role

    refresh_res = await api_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    assert refresh_res.json()["user"]["email"] == email


async def test_sc_coach_blocked_from_detailed_food_logs(api_client: AsyncClient):
    coach = await _login(api_client, ROLE_EMAILS["SC_COACH"])
    res = await api_client.get(
        f"/api/v1/athletes/{ATH_001_ID}/food-logs/detail",
        headers=_auth_header(coach["access_token"]),
    )
    assert res.status_code == 403

    # Meanwhile assigned dietitian CAN view detailed food logs
    dietitian = await _login(api_client, ROLE_EMAILS["SPORTS_DIETITIAN"])
    res_d = await api_client.get(
        f"/api/v1/athletes/{ATH_001_ID}/food-logs/detail",
        headers=_auth_header(dietitian["access_token"]),
    )
    assert res_d.status_code == 200


async def test_sc_coach_nutrition_summary_requires_active_pdpa_consent(
    api_client: AsyncClient,
):
    coach = await _login(api_client, ROLE_EMAILS["SC_COACH"])
    admin = await _login(api_client, ROLE_EMAILS["ORG_ADMIN"])
    athlete = await _login(api_client, ROLE_EMAILS["ATHLETE"])

    # ATH-002 has share_nutrition_summary_with_coach=False -> Coach gets 403
    res_denied = await api_client.get(
        f"/api/v1/athletes/{ATH_002_ID}/nutrition-summary",
        headers=_auth_header(coach["access_token"]),
    )
    assert res_denied.status_code == 403

    # Athlete profile allowed_tabs for coach excludes "nutrition" when unconsented
    prof_denied = await api_client.get(
        f"/api/v1/athletes/{ATH_002_ID}/profile",
        headers=_auth_header(coach["access_token"]),
    )
    assert prof_denied.status_code == 200
    assert "nutrition" not in prof_denied.json()["allowed_tabs"]

    # ATH-001 initially grants consent -> Coach succeeds
    res_ok = await api_client.get(
        f"/api/v1/athletes/{ATH_001_ID}/nutrition-summary",
        headers=_auth_header(coach["access_token"]),
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["consent_active"] is True

    # Athlete revokes consent by creating a new consent version with share=False
    revoke_res = await api_client.post(
        f"/api/v1/athletes/{ATH_001_ID}/consents",
        headers=_auth_header(athlete["access_token"]),
        json={
            "consent_version": "PDPA-v1.1-test",
            "share_nutrition_summary_with_coach": False,
            "allow_ai_food_processing": True,
            "reason": "Unit test revocation",
        },
    )
    assert revoke_res.status_code == 201

    # Coach is immediately blocked again (403) and loses "nutrition" tab
    res_after_revoke = await api_client.get(
        f"/api/v1/athletes/{ATH_001_ID}/nutrition-summary",
        headers=_auth_header(coach["access_token"]),
    )
    assert res_after_revoke.status_code == 403

    prof_after = await api_client.get(
        f"/api/v1/athletes/{ATH_001_ID}/profile",
        headers=_auth_header(coach["access_token"]),
    )
    assert "nutrition" not in prof_after.json()["allowed_tabs"]

    # Restore ATH-001 consent back to True for clean seeded state
    restore = await api_client.post(
        f"/api/v1/athletes/{ATH_001_ID}/consents",
        headers=_auth_header(admin["access_token"]),
        json={
            "consent_version": "PDPA-v1.0",
            "share_nutrition_summary_with_coach": True,
            "allow_ai_food_processing": True,
            "reason": "Restore seeded consent state",
        },
    )
    assert restore.status_code == 201


async def test_cross_tenant_isolation_org_b_cannot_read_org_a(api_client: AsyncClient):
    org_b = await _login(api_client, "admin@isolation-demo.local")
    res = await api_client.get(
        f"/api/v1/athletes/{ATH_001_ID}/profile",
        headers=_auth_header(org_b["access_token"]),
    )
    assert res.status_code in {403, 404}

    list_res = await api_client.get(
        "/api/v1/athletes",
        headers=_auth_header(org_b["access_token"]),
    )
    assert list_res.status_code == 200
    assert list_res.json() == []
