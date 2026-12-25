"""RBAC privacy wall regression tests for nutrition plans, templates, AI summary, and blind mode."""

import copy
import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, update

from app.models import (
    AthleteCareAssignment,
    AthleteProfile,
    AuditLog,
    DataConsent,
    FoodLog,
    NutritionPlan,
    NutritionPlanMeal,
)

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
DIETITIAN_ID = uuid.uuid5(SEED_NS, "user-dietitian-a")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")  # coach consent=True, FULL_MACROS
ATH_002_ID = uuid.uuid5(SEED_NS, "ath-002")  # coach consent=False, PORTION_BLOCKS
RICE_ID = uuid.uuid5(SEED_NS, "food-rice-jasmine-cooked")


async def _login(client: AsyncClient, email: str) -> dict:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": DEMO_PASS},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_plan(client: AsyncClient, dietitian_token: str, athlete_id: uuid.UUID) -> uuid.UUID:
    res = await client.post(
        "/api/v1/nutrition-plans",
        headers=_hdr(dietitian_token),
        json={
            "athlete_id": str(athlete_id),
            "title": "Privacy Test Plan",
            "season_phase": "IN_SEASON",
            "day_type": "MODERATE",
            "reference_weight_kg": 60.0,
            "meals": [
                {
                    "meal_slot": "LUNCH",
                    "sort_order": 1,
                    "items": [
                        {
                            "food_item_id": str(RICE_ID),
                            "portion_g": 180,
                            "servings_count": 3.0,
                            "unit_name": "ทัพพี",
                        }
                    ],
                }
            ],
        },
    )
    assert res.status_code == 201, res.text
    return uuid.UUID(res.json()["id"])


async def _cleanup_plan(owner_session, plan_id: uuid.UUID) -> None:
    await owner_session.execute(
        delete(NutritionPlanMeal).where(NutritionPlanMeal.plan_id == plan_id)
    )
    await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == plan_id))
    await owner_session.execute(delete(NutritionPlan).where(NutritionPlan.id == plan_id))
    await owner_session.commit()


@pytest.mark.parametrize(
    ("email", "athlete_id", "expected_status"),
    [
        ("admin@kasem-demo.local", ATH_002_ID, 403),
        ("dietitian@kasem-demo.local", ATH_001_ID, 200),
        ("coach@kasem-demo.local", ATH_001_ID, 403),  # coach with consent still cannot read full plan
        ("coach@kasem-demo.local", ATH_002_ID, 403),  # coach without consent
        ("staff@kasem-demo.local", ATH_002_ID, 403),
        ("athlete1@kasem-demo.local", ATH_001_ID, 200),
    ],
)
async def test_a1_meal_plan_endpoints_enforce_meal_plan_scope(
    api_client: AsyncClient,
    owner_session,
    email: str,
    athlete_id: uuid.UUID,
    expected_status: int,
):
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    viewer = await _login(api_client, email)
    plan_id = await _create_plan(api_client, dietitian["access_token"], athlete_id)
    try:
        active_res = await api_client.get(
            f"/api/v1/athletes/{athlete_id}/plans/active",
            headers=_hdr(viewer["access_token"]),
        )
        assert active_res.status_code == expected_status, active_res.text

        hist_res = await api_client.get(
            f"/api/v1/athletes/{athlete_id}/plans/history",
            headers=_hdr(viewer["access_token"]),
        )
        assert hist_res.status_code == expected_status, hist_res.text
    finally:
        await _cleanup_plan(owner_session, plan_id)


async def test_a1_unassigned_dietitian_denied_plan_and_summary(
    api_client: AsyncClient,
    owner_session,
):
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    plan_id = await _create_plan(api_client, dietitian["access_token"], ATH_002_ID)
    assign_id = uuid.uuid5(SEED_NS, "ath-002-assign-dietitian")

    try:
        # Remove both care assignment and primary_dietitian_id temporarily
        await owner_session.execute(
            delete(AthleteCareAssignment).where(AthleteCareAssignment.id == assign_id)
        )
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_002_ID)
            .values(primary_dietitian_id=None)
        )
        await owner_session.commit()

        assert (
            await api_client.get(
                f"/api/v1/athletes/{ATH_002_ID}/plans/active",
                headers=_hdr(dietitian["access_token"]),
            )
        ).status_code == 403
        assert (
            await api_client.get(
                f"/api/v1/athletes/{ATH_002_ID}/plans/history",
                headers=_hdr(dietitian["access_token"]),
            )
        ).status_code == 403
        assert (
            await api_client.post(
                f"/api/v1/ai/athletes/{ATH_002_ID}/weekly-summary",
                headers=_hdr(dietitian["access_token"]),
            )
        ).status_code == 403
        # A2: unassigned dietitian cannot copy ATH-002's plan to ATH-001
        copy_res = await api_client.post(
            f"/api/v1/nutrition-plans/{plan_id}/copy",
            headers=_hdr(dietitian["access_token"]),
            json={"target_athlete_id": str(ATH_001_ID), "auto_scale_by_weight": True},
        )
        assert copy_res.status_code == 403, copy_res.text
        # If copy succeeded erroneously, clean it up so DB stays clean
        if copy_res.status_code == 201:
            await _cleanup_plan(owner_session, uuid.UUID(copy_res.json()["id"]))
    finally:
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_002_ID)
            .values(primary_dietitian_id=DIETITIAN_ID)
        )
        existing_assign = await owner_session.get(AthleteCareAssignment, assign_id)
        if existing_assign is None:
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
        await owner_session.commit()
        await _cleanup_plan(owner_session, plan_id)


@pytest.mark.parametrize(
    ("email", "expected_status"),
    [
        ("dietitian@kasem-demo.local", 200),
        ("admin@kasem-demo.local", 403),
        ("coach@kasem-demo.local", 403),
        ("staff@kasem-demo.local", 403),
        ("athlete1@kasem-demo.local", 403),
    ],
)
async def test_a2_list_templates_dietitian_only(
    api_client: AsyncClient,
    email: str,
    expected_status: int,
):
    viewer = await _login(api_client, email)
    res = await api_client.get(
        "/api/v1/nutrition-plans/templates",
        headers=_hdr(viewer["access_token"]),
    )
    assert res.status_code == expected_status, res.text


@pytest.mark.parametrize(
    ("email", "athlete_id", "expected_status"),
    [
        ("admin@kasem-demo.local", ATH_001_ID, 403),
        ("dietitian@kasem-demo.local", ATH_001_ID, 200),
        ("coach@kasem-demo.local", ATH_001_ID, 403),
        ("coach@kasem-demo.local", ATH_002_ID, 403),
        ("staff@kasem-demo.local", ATH_002_ID, 200),
        ("athlete1@kasem-demo.local", ATH_001_ID, 403),
    ],
)
async def test_a3_weekly_summary_rbac_matrix(
    api_client: AsyncClient,
    email: str,
    athlete_id: uuid.UUID,
    expected_status: int,
):
    viewer = await _login(api_client, email)
    res = await api_client.post(
        f"/api/v1/ai/athletes/{athlete_id}/weekly-summary",
        headers=_hdr(viewer["access_token"]),
    )
    assert res.status_code == expected_status, res.text


async def test_a4_blind_calorie_masks_ai_raw_output_without_mutating_db(
    api_client: AsyncClient,
    owner_session,
):
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    log_id: uuid.UUID | None = None
    original_ai_output = {
        "stage1_provider": "mock",
        "overall_confidence": 0.85,
        "detected_items": [{"label_th": "ข้าวสวยหอมมะลิ", "estimated_grams": 180}],
        "matched_items": [
            {
                "food_item_id": str(RICE_ID),
                "name_th": "ข้าวสวยหอมมะลิ",
                "portion_g": 180.0,
                "unit_label": "3 ทัพพี",
                "kcal": 234.0,
                "protein_g": 4.86,
                "carbs_g": 50.76,
                "fat_g": 0.54,
                "sodium_mg": 1.8,
            }
        ],
        "clarification_questions": [],
    }

    try:
        # Insert FoodLog directly via owner_session with deterministic ai_raw_output
        log_id = uuid.uuid4()
        owner_session.add(
            FoodLog(
                id=log_id,
                organization_id=ORG_A_ID,
                athlete_id=ATH_001_ID,
                log_date=date.today(),
                meal_slot="LUNCH",
                input_method="PHOTO",
                raw_athlete_input="ข้าวสวย",
                workflow_status="AI_PROCESSED",
                ai_raw_output=copy.deepcopy(original_ai_output),
                ai_confidence_score=Decimal("0.850"),
                is_clinically_verified=False,
                total_kcal=Decimal("234.00"),
                total_pro_g=Decimal("4.86"),
                total_cho_g=Decimal("50.76"),
                total_fat_g=Decimal("0.54"),
                total_sodium_mg=Decimal("1.80"),
            )
        )
        # Switch ATH-001 temporarily to ADHERENCE_ONLY
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_001_ID)
            .values(nutrition_display_mode="ADHERENCE_ONLY")
        )
        await owner_session.commit()

        res = await api_client.get(
            f"/api/v1/food-logs/{log_id}",
            headers=_hdr(athlete["access_token"]),
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["total_kcal"] is None
        assert data["total_pro_g"] is None
        masked_item = data["ai_raw_output"]["matched_items"][0]
        for forbidden in ("kcal", "protein_g", "carbs_g", "fat_g", "sodium_mg"):
            assert forbidden not in masked_item, f"{forbidden} leaked in ai_raw_output"

        # Also check PORTION_BLOCKS hides kcal while keeping macros
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_001_ID)
            .values(nutrition_display_mode="PORTION_BLOCKS")
        )
        await owner_session.commit()
        res_pb = await api_client.get(
            f"/api/v1/food-logs/{log_id}",
            headers=_hdr(athlete["access_token"]),
        )
        assert res_pb.status_code == 200
        pb_data = res_pb.json()
        assert pb_data["total_kcal"] is None
        pb_item = pb_data["ai_raw_output"]["matched_items"][0]
        assert "kcal" not in pb_item
        assert pb_item["carbs_g"] == 50.76

        # DB row must remain 100% untouched
        owner_session.expire_all()
        db_log = await owner_session.get(FoodLog, log_id)
        assert db_log is not None
        assert db_log.ai_raw_output == original_ai_output
    finally:
        await owner_session.execute(
            update(AthleteProfile)
            .where(AthleteProfile.id == ATH_001_ID)
            .values(nutrition_display_mode="FULL_MACROS")
        )
        if log_id is not None:
            await owner_session.execute(delete(FoodLog).where(FoodLog.id == log_id))
        await owner_session.commit()
