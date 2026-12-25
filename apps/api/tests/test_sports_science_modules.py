import uuid
from datetime import date, timedelta

from httpx import AsyncClient
from sqlalchemy import delete

from app.models import (
    Notification,
    PerformanceTest,
    RecoveryLog,
    TrainingSession,
)
from app.modules.sports_science.training_router import compute_acwr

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


def test_acwr_computation_exact():
    today = date(2026, 12, 20)
    sessions = [
        TrainingSession(session_date=today - timedelta(days=i), srpe_load=400)
        for i in range(28)
    ]
    res = compute_acwr(sessions, as_of=today)
    assert res["acute_load_7d"] == 2800
    assert res["chronic_load_28d_avg"] == 2800.0
    assert res["acwr"] == 1.0


async def test_training_performance_recovery_and_cross_module_overview(
    api_client: AsyncClient, owner_session
):
    coach = await _login(api_client, "coach@kasem-demo.local")
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    ts_id: uuid.UUID | None = None
    pt_id: uuid.UUID | None = None
    rec_id: uuid.UUID | None = None

    try:
        ts_res = await api_client.post(
            f"/api/v1/athletes/{ATH_001_ID}/training-sessions",
            headers=_hdr(coach["access_token"]),
            json={
                "session_type": "CONDITIONING",
                "duration_min": 60,
                "rpe_score": 8,
                "estimated_eee_kcal": 480,
            },
        )
        assert ts_res.status_code == 201, ts_res.text
        ts = ts_res.json()
        ts_id = uuid.UUID(ts["id"])
        assert ts["srpe_load"] == 480

        pt_res = await api_client.post(
            f"/api/v1/athletes/{ATH_001_ID}/performance-tests",
            headers=_hdr(coach["access_token"]),
            json={
                "test_type": "CMJ",
                "value": 46.5,
                "unit": "cm",
                "percentile_norm": 82.0,
            },
        )
        assert pt_res.status_code == 201, pt_res.text
        pt_id = uuid.UUID(pt_res.json()["id"])

        rec_res = await api_client.post(
            f"/api/v1/athletes/{ATH_001_ID}/recovery-logs",
            headers=_hdr(athlete["access_token"]),
            json={
                "log_date": "2026-12-20",
                "sleep_hours": 7.5,
                "sleep_quality": 4,
                "muscle_soreness": 3,
                "fatigue_score": 3,
                "mood_score": 4,
                "gi_distress_flag": True,
            },
        )
        assert rec_res.status_code == 201, rec_res.text
        rec_id = uuid.UUID(rec_res.json()["id"])

        # Cross-module overview returns 4 independent cards
        ov_res = await api_client.get(
            f"/api/v1/athletes/{ATH_001_ID}/cross-module-overview?days=14",
            headers=_hdr(coach["access_token"]),
        )
        assert ov_res.status_code == 200
        ov = ov_res.json()
        assert "nutrition_card" in ov
        assert "training_card" in ov
        assert "recovery_card" in ov
        assert "performance_card" in ov
        assert len(ov["timeline"]) == 14
    finally:
        if rec_id:
            await owner_session.execute(
                delete(Notification).where(Notification.linked_entity_id == rec_id)
            )
            await owner_session.execute(delete(RecoveryLog).where(RecoveryLog.id == rec_id))
        if pt_id:
            await owner_session.execute(delete(PerformanceTest).where(PerformanceTest.id == pt_id))
        if ts_id:
            await owner_session.execute(delete(TrainingSession).where(TrainingSession.id == ts_id))
        await owner_session.commit()
