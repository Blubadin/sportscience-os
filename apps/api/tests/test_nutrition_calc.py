import uuid

from httpx import AsyncClient
from sqlalchemy import delete, select

from app.models import AuditLog, NutritionPlan, NutritionPlanMeal
from app.modules.nutrition.calc_engine import (
    calculate_energy_availability,
    calculate_protein_pacing,
    calculate_rmr,
    calculate_sweat_rate,
    get_periodized_macro_targets,
    rescale_meal_plan_items,
)

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")  # ~69.4 kg
ATH_004_ID = uuid.uuid5(SEED_NS, "ath-004")  # ~84.0 kg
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


def test_cunningham_and_mifflin_rmr():
    cunn = calculate_rmr(70.0, 175.0, 21, "MALE", ffm_kg=58.4)
    assert cunn.formula == "CUNNINGHAM_1980"
    assert cunn.rmr_kcal == 1784.8

    miff_m = calculate_rmr(70.0, 175.0, 25, "MALE", ffm_kg=None)
    assert miff_m.formula == "MIFFLIN_ST_JEOR"
    # 700 + 1093.75 - 125 + 5 = 1673.8
    assert miff_m.rmr_kcal == 1673.8

    miff_f = calculate_rmr(58.0, 165.0, 22, "FEMALE", ffm_kg=None)
    # 580 + 1031.25 - 110 - 161 = 1340.3
    assert miff_f.rmr_kcal == 1340.3


def test_energy_availability_thresholds():
    lea = calculate_energy_availability(2000, 500, 58)
    assert lea["ea_kcal_per_kg_ffm"] == 25.86
    assert lea["status"] == "LEA_RED_S_RISK"

    caution = calculate_energy_availability(2700, 500, 58)
    assert caution["status"] == "CAUTION"

    optimal = calculate_energy_availability(3300, 500, 58)
    assert optimal["status"] == "OPTIMAL"


def test_copy_plan_rescale_70_to_84_exact_1_20x():
    meals = [
        {
            "meal_slot": "LUNCH",
            "items": [
                {
                    "name_th": "ข้าวสวยหอมมะลิ",
                    "portion_g": 200.0,
                    "servings_count": 3.0,
                    "unit_name": "ทัพพี",
                    "kcal": 260.0,
                    "protein_g": 5.4,
                }
            ],
        }
    ]
    scaled = rescale_meal_plan_items(meals, source_weight_kg=70.0, target_weight_kg=84.0)
    item = scaled[0]["items"][0]
    assert item["scale_factor"] == 1.2
    assert item["portion_g"] == 240.0
    assert item["kcal"] == 312.0
    # 3.0 * 1.2 = 3.6 -> snaps cleanly to nearest 0.5 = 3.5 ทัพพี
    assert item["servings_count"] == 3.5
    assert item["unit_label"] == "3.5 ทัพพี"


def test_periodized_presets_protein_pacing_and_sweat_rate():
    heavy = get_periodized_macro_targets(70.0, "HEAVY")
    assert heavy["target_cho_g_per_kg"] == 8.5
    assert heavy["target_pro_g_per_kg"] == 2.0

    pacing = calculate_protein_pacing(
        [
            {"meal_slot": "BREAKFAST", "items": [{"protein_g": 24.0}]},
            {"meal_slot": "POST_TRAINING", "items": [{"protein_g": 10.0}]},
        ],
        70.0,
    )
    assert pacing[0]["status"] == "OPTIMAL"
    assert pacing[1]["status"] == "LOW"

    sweat = calculate_sweat_rate(70.0, 68.0, fluid_l=0.5, urine_l=0.0, duration_hr=1.5)
    assert sweat["dehydration_pct"] == 2.86
    assert sweat["dehydration_alert"] is True
    assert sweat["sweat_rate_l_hr"] == 1.67
    assert sweat["rehydration_target_ml"] == 2500


async def test_versioned_plan_edit_archives_v1_and_copy_auto_scales(
    api_client: AsyncClient, owner_session
):
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    headers = _hdr(dietitian["access_token"])
    created_ids: list[uuid.UUID] = []

    try:
        create_res = await api_client.post(
            "/api/v1/nutrition-plans",
            headers=headers,
            json={
                "athlete_id": str(ATH_001_ID),
                "title": "Badminton Heavy Day",
                "season_phase": "IN_SEASON",
                "day_type": "HEAVY",
                "reference_weight_kg": 70.0,
                "meals": [
                    {
                        "meal_slot": "POST_TRAINING",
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
        assert create_res.status_code == 201, create_res.text
        v1 = create_res.json()
        v1_id = uuid.UUID(v1["id"])
        created_ids.append(v1_id)
        assert v1["version_number"] == 1
        assert v1["status"] == "ACTIVE"

        # Editing active plan creates v2, archives v1, logs audit
        upd_res = await api_client.put(
            f"/api/v1/nutrition-plans/{v1_id}",
            headers=headers,
            json={
                "adjustment_reason": "เพิ่มคาร์บหลังแมตช์ 3 เซต",
                "target_cho_g_per_kg": 9.5,
            },
        )
        assert upd_res.status_code == 200, upd_res.text
        v2 = upd_res.json()
        v2_id = uuid.UUID(v2["id"])
        created_ids.append(v2_id)
        assert v2["version_number"] == 2
        assert v2["parent_plan_id"] == str(v1_id)
        assert v2["adjustment_reason"] == "เพิ่มคาร์บหลังแมตช์ 3 เซต"

        old_row = await owner_session.get(NutritionPlan, v1_id)
        assert old_row.status == "ARCHIVED"

        audit_res = await owner_session.execute(
            select(AuditLog).where(
                AuditLog.entity_id == v2_id,
                AuditLog.action == "UPDATE_PLAN",
            )
        )
        assert audit_res.scalar_one_or_none() is not None

        # Copy v2 (70 kg) -> ATH-2026-004 (84.0 kg) with auto_scale_by_weight=True -> 1.20x
        copy_res = await api_client.post(
            f"/api/v1/nutrition-plans/{v2_id}/copy",
            headers=headers,
            json={
                "target_athlete_id": str(ATH_004_ID),
                "auto_scale_by_weight": True,
            },
        )
        assert copy_res.status_code == 201, copy_res.text
        copied = copy_res.json()
        created_ids.append(uuid.UUID(copied["id"]))
        assert copied["meals"][0]["items"][0]["portion_g"] == 216.0  # 180 * 1.20
    finally:
        for pid in created_ids:
            await owner_session.execute(
                delete(NutritionPlanMeal).where(NutritionPlanMeal.plan_id == pid)
            )
            await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == pid))
        # Delete children before parents to satisfy self-FK parent_plan_id
        for pid in reversed(created_ids):
            await owner_session.execute(
                delete(NutritionPlan).where(NutritionPlan.id == pid)
            )
        await owner_session.commit()
