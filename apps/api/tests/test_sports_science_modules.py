import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, update

from app.models import (
    AthleteCareAssignment,
    AthleteProfile,
    DataConsent,
    FoodLog,
    Notification,
    PerformanceTest,
    RecoveryLog,
    TrainingSession,
)
from app.modules.sports_science.training_router import compute_acwr

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
DIETITIAN_ID = uuid.uuid5(SEED_NS, "user-dietitian-a")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")
ATH_002_ID = uuid.uuid5(SEED_NS, "ath-002")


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


@pytest.mark.parametrize(
    ("email", "athlete_id", "expected_visibility"),
    [
        ("admin@kasem-demo.local", ATH_001_ID, "HIDDEN"),
        ("dietitian@kasem-demo.local", ATH_001_ID, "FULL"),
        ("coach@kasem-demo.local", ATH_001_ID, "FULL"),   # ATH-001 consented
        ("coach@kasem-demo.local", ATH_002_ID, "HIDDEN"), # ATH-002 no consent
        ("staff@kasem-demo.local", ATH_002_ID, "FULL"),
        ("athlete1@kasem-demo.local", ATH_001_ID, "FULL"),
    ],
)
async def test_a5_cross_module_overview_nutrition_visibility_matrix(
    api_client: AsyncClient,
    owner_session,
    email: str,
    athlete_id: uuid.UUID,
    expected_visibility: str,
):
    viewer = await _login(api_client, email)
    food_id = uuid.uuid4()
    owner_session.add(
        FoodLog(
            id=food_id,
            organization_id=ORG_A_ID,
            athlete_id=athlete_id,
            log_date=date.today(),
            meal_slot="LUNCH",
            input_method="DB_SEARCH",
            workflow_status="FEEDBACK_SENT",
            is_clinically_verified=True,
            total_kcal=Decimal("1800.00"),
            total_pro_g=Decimal("90.00"),
            total_cho_g=Decimal("220.00"),
            total_fat_g=Decimal("50.00"),
            total_sodium_mg=Decimal("800.00"),
        )
    )
    await owner_session.commit()
    try:
        res = await api_client.get(
            f"/api/v1/athletes/{athlete_id}/cross-module-overview?days=7",
            headers=_hdr(viewer["access_token"]),
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["nutrition_visibility"] == expected_visibility
        if expected_visibility == "HIDDEN":
            assert data["nutrition_card"] is None
            for day in data["timeline"]:
                assert "intake_kcal" in day and day["intake_kcal"] is None
                assert "cho_g" in day and day["cho_g"] is None
                assert "ea_kcal_per_kg_ffm" in day and day["ea_kcal_per_kg_ffm"] is None
                assert "srpe_load" in day
                assert "eee_kcal" in day
                assert "sleep_hours" in day
                assert "gi_distress_flag" in day
        else:
            assert data["nutrition_card"] is not None
            assert data["nutrition_card"]["avg_intake_kcal"] == 1800.0
            today_row = data["timeline"][-1]
            assert today_row["intake_kcal"] == 1800.0
            assert today_row["cho_g"] == 220.0
            assert today_row["ea_kcal_per_kg_ffm"] is not None
    finally:
        await owner_session.execute(delete(FoodLog).where(FoodLog.id == food_id))
        await owner_session.commit()


async def test_a5_cross_module_unassigned_dietitian_403_and_coach_consent_revoke(
    api_client: AsyncClient, owner_session
):
    from sqlalchemy import desc, select

    coach = await _login(api_client, "coach@kasem-demo.local")
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    assign_id = uuid.uuid5(SEED_NS, "ath-002-assign-dietitian")
    food_id = uuid.uuid4()
    active_consent = (
        await owner_session.execute(
            select(DataConsent)
            .where(
                DataConsent.athlete_id == ATH_001_ID,
                DataConsent.revoked_at.is_(None),
            )
            .order_by(desc(DataConsent.consented_at))
            .limit(1)
        )
    ).scalar_one()
    consent_id = active_consent.id
    original_share = active_consent.share_nutrition_summary_with_coach

    owner_session.add(
        FoodLog(
            id=food_id,
            organization_id=ORG_A_ID,
            athlete_id=ATH_001_ID,
            log_date=date.today(),
            meal_slot="DINNER",
            input_method="DB_SEARCH",
            workflow_status="FEEDBACK_SENT",
            is_clinically_verified=True,
            total_kcal=Decimal("1500.00"),
            total_cho_g=Decimal("180.00"),
            total_pro_g=Decimal("70.00"),
            total_fat_g=Decimal("40.00"),
            total_sodium_mg=Decimal("500.00"),
        )
    )
    await owner_session.commit()

    try:
        # Unassigned dietitian gets 403 on entire cross-module endpoint
        await owner_session.execute(
            delete(AthleteCareAssignment).where(AthleteCareAssignment.id == assign_id)
        )
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_002_ID)
            .values(primary_dietitian_id=None)
        )
        await owner_session.commit()
        unassigned_res = await api_client.get(
            f"/api/v1/athletes/{ATH_002_ID}/cross-module-overview?days=7",
            headers=_hdr(dietitian["access_token"]),
        )
        assert unassigned_res.status_code == 403, unassigned_res.text

        # Revoke ATH-001 coach consent -> nutrition immediately HIDDEN
        await owner_session.execute(
            update(DataConsent)
            .where(DataConsent.id == consent_id)
            .values(share_nutrition_summary_with_coach=False)
        )
        await owner_session.commit()
        revoked_res = await api_client.get(
            f"/api/v1/athletes/{ATH_001_ID}/cross-module-overview?days=7",
            headers=_hdr(coach["access_token"]),
        )
        assert revoked_res.status_code == 200
        rev_data = revoked_res.json()
        assert rev_data["nutrition_visibility"] == "HIDDEN"
        assert rev_data["nutrition_card"] is None
        assert all(d["intake_kcal"] is None and d["cho_g"] is None for d in rev_data["timeline"])
    finally:
        await owner_session.execute(
            update(DataConsent)
            .where(DataConsent.id == consent_id)
            .values(share_nutrition_summary_with_coach=original_share)
        )
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_002_ID)
            .values(primary_dietitian_id=DIETITIAN_ID)
        )
        if await owner_session.get(AthleteCareAssignment, assign_id) is None:
            owner_session.add(
                AthleteCareAssignment(
                    id=assign_id,
                    organization_id=ORG_A_ID,
                    athlete_id=ATH_002_ID,
                    staff_user_id=DIETITIAN_ID,
                    assignment_role="PRIMARY_DIETITIAN",
                    can_view_detailed_food_logs=True,
                    can_view_nutrition_summary=True,
                )
            )
        await owner_session.execute(delete(FoodLog).where(FoodLog.id == food_id))
        await owner_session.commit()


async def test_a5_cross_module_athlete_blind_modes(
    api_client: AsyncClient, owner_session
):
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    food_id = uuid.uuid4()
    owner_session.add(
        FoodLog(
            id=food_id,
            organization_id=ORG_A_ID,
            athlete_id=ATH_001_ID,
            log_date=date.today(),
            meal_slot="LUNCH",
            input_method="DB_SEARCH",
            workflow_status="FEEDBACK_SENT",
            is_clinically_verified=True,
            total_kcal=Decimal("1600.00"),
            total_cho_g=Decimal("200.00"),
            total_pro_g=Decimal("80.00"),
            total_fat_g=Decimal("45.00"),
            total_sodium_mg=Decimal("600.00"),
        )
    )
    await owner_session.commit()
    try:
        # PORTION_BLOCKS: MASKED, avg_intake_kcal/intake_kcal/ea are None, cho_g kept
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_001_ID)
            .values(nutrition_display_mode="PORTION_BLOCKS")
        )
        await owner_session.commit()
        pb = (
            await api_client.get(
                f"/api/v1/athletes/{ATH_001_ID}/cross-module-overview?days=7",
                headers=_hdr(athlete["access_token"]),
            )
        ).json()
        assert pb["nutrition_visibility"] == "MASKED"
        assert pb["nutrition_card"]["avg_intake_kcal"] is None
        assert pb["nutrition_card"]["logged_meals_count"] == 1
        assert pb["timeline"][-1]["intake_kcal"] is None
        assert pb["timeline"][-1]["ea_kcal_per_kg_ffm"] is None
        assert pb["timeline"][-1]["cho_g"] == 200.0

        # ADHERENCE_ONLY: MASKED, avg_intake_kcal/intake_kcal/ea/cho_g are all None
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_001_ID)
            .values(nutrition_display_mode="ADHERENCE_ONLY")
        )
        await owner_session.commit()
        ao = (
            await api_client.get(
                f"/api/v1/athletes/{ATH_001_ID}/cross-module-overview?days=7",
                headers=_hdr(athlete["access_token"]),
            )
        ).json()
        assert ao["nutrition_visibility"] == "MASKED"
        assert ao["nutrition_card"]["avg_intake_kcal"] is None
        assert ao["nutrition_card"]["logged_meals_count"] == 1
        assert ao["timeline"][-1]["intake_kcal"] is None
        assert ao["timeline"][-1]["ea_kcal_per_kg_ffm"] is None
        assert ao["timeline"][-1]["cho_g"] is None
    finally:
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_001_ID)
            .values(nutrition_display_mode="FULL_MACROS")
        )
        await owner_session.execute(delete(FoodLog).where(FoodLog.id == food_id))
        await owner_session.commit()
