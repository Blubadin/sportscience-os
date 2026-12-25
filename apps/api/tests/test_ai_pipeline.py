import uuid
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import delete

from app.models import FoodLog
from app.modules.ai_intelligence.food_recognition import apply_clarification_answers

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


def test_clarification_qa_adjusts_macros_deterministically():
    base = [
        {
            "food_item_id": "x1",
            "name_th": "ผัดกะเพราอกไก่",
            "portion_g": 200.0,
            "kcal": 400.0,
            "protein_g": 24.0,
            "carbs_g": 40.0,
            "fat_g": 12.0,
            "sodium_mg": 600.0,
        }
    ]
    adjusted, totals = apply_clarification_answers(
        base, {"portion_consumed": 0.5, "oil_usage_fat_delta_g": 10.0}
    )
    # 0.5x -> portion 100g, fat 6g + 10g oil = 16g, kcal 200 + (10*9) = 290
    assert adjusted[0]["portion_g"] == 100.0
    assert totals["total_fat_g"] == Decimal("16.00")
    assert totals["total_kcal"] == Decimal("290.00")


async def test_two_stage_ai_pipeline_and_weekly_summary_guardrails(
    api_client: AsyncClient, owner_session
):
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    log_id: uuid.UUID | None = None

    try:
        # Create submitted meal log with text note
        create_res = await api_client.post(
            f"/api/v1/athletes/{ATH_001_ID}/food-logs",
            headers=_hdr(athlete["access_token"]),
            json={
                "meal_slot": "LUNCH",
                "input_method": "PHOTO",
                "raw_athlete_input": "ข้าวสวยกับผัดกะเพราอกไก่",
                "items": [],
            },
        )
        assert create_res.status_code == 201, create_res.text
        log_id = uuid.UUID(create_res.json()["id"])

        # Run Stage 1 (MockVLMAdapter) + Stage 2 (deterministic DB lookup)
        ai_res = await api_client.post(
            f"/api/v1/ai/food-logs/{log_id}/analyze",
            headers=_hdr(athlete["access_token"]),
        )
        assert ai_res.status_code == 200, ai_res.text
        analyzed = ai_res.json()
        # Strict AI separation guardrail
        assert analyzed["is_clinically_verified"] is False
        assert analyzed["workflow_status"] == "NEEDS_CLARIFICATION"
        assert len(analyzed["ai_raw_output"]["clarification_questions"]) <= 2
        assert len(analyzed["ai_raw_output"]["matched_items"]) >= 1
        assert Decimal(analyzed["total_kcal"]) > 0

        # Apply Clarification Q&A answers
        clarify_res = await api_client.post(
            f"/api/v1/ai/food-logs/{log_id}/clarify",
            headers=_hdr(athlete["access_token"]),
            json={
                "portion_consumed": 0.5,
                "oil_usage_fat_delta_g": 10.0,
            },
        )
        assert clarify_res.status_code == 200, clarify_res.text
        clarified = clarify_res.json()
        assert clarified["is_clinically_verified"] is False
        assert clarified["workflow_status"] == "DIETITIAN_REVIEW"

        # Weekly AI Summary includes citations and never prescribes autonomously
        summary_res = await api_client.post(
            f"/api/v1/ai/athletes/{ATH_001_ID}/weekly-summary",
            headers=_hdr(dietitian["access_token"]),
        )
        assert summary_res.status_code == 200, summary_res.text
        summary = summary_res.json()
        assert summary["autonomous_prescription"] is False
        assert "Suggested Review" in summary["suggested_review"]
        assert summary["has_unverified_entries"] is True
        assert str(log_id) in summary["bullets"][0]["citations"]
    finally:
        if log_id is not None:
            await owner_session.execute(delete(FoodLog).where(FoodLog.id == log_id))
            await owner_session.commit()
