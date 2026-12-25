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
