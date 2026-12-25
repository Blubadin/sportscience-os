import uuid
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import delete, update

from app.models import AuditLog, FoodLog, Message

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")  # Linked to athlete1, FULL_MACROS
ATH_002_ID = uuid.uuid5(SEED_NS, "ath-002")  # PORTION_BLOCKS
KAPRAO_ID = uuid.uuid5(SEED_NS, "food-kaprao-chicken-rice")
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


async def test_thai_food_search_returns_household_servings(api_client: AsyncClient):
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    res = await api_client.get(
        "/api/v1/foods/search?q=กะเพรา", headers=_hdr(athlete["access_token"])
    )
    assert res.status_code == 200
    items = res.json()
    assert len(items) >= 1
    kaprao = next((i for i in items if "กะเพรา" in i["name_th"]), None)
    assert kaprao is not None
    assert len(kaprao["household_servings"]) >= 1
    assert any(s["unit"] for s in kaprao["household_servings"])


async def test_full_food_log_workflow_and_immutability(
    api_client: AsyncClient, owner_session
):
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    coach = await _login(api_client, "coach@kasem-demo.local")
    log_id: uuid.UUID | None = None

    try:
        # 1. Athlete creates food log with initial AI snapshot
        ai_snapshot = {"detected": [{"label_th": "ข้าวผัดกะเพราอกไก่", "confidence": 0.82}]}
        create_res = await api_client.post(
            f"/api/v1/athletes/{ATH_001_ID}/food-logs",
            headers=_hdr(athlete["access_token"]),
            json={
                "meal_slot": "LUNCH",
                "input_method": "PHOTO",
                "raw_athlete_input": "กะเพราอกไก่ 1 จาน",
                "items": [
                    {
                        "food_item_id": str(KAPRAO_ID),
                        "portion_g": 320,
                        "unit_label": "1 จาน",
                        "servings_count": 1,
                    }
                ],
            },
        )
        assert create_res.status_code == 201, create_res.text
        created = create_res.json()
        log_id = uuid.UUID(created["id"])
        # The AI snapshot is written by the server, never accepted from the client
        await owner_session.execute(
            update(FoodLog)
            .where(FoodLog.id == log_id)
            .values(ai_raw_output=ai_snapshot, ai_confidence_score=Decimal("0.82"))
        )
        await owner_session.commit()
        assert created["workflow_status"] == "SUBMITTED"
        assert created["is_clinically_verified"] is False
        # Deterministic math: 168 kcal/100g * 3.2 = 537.60
        assert Decimal(created["total_kcal"]) == Decimal("537.60")

        # 2. Invalid state transition: SUBMITTED -> ATHLETE_ACKNOWLEDGED must return 409
        bad_ack = await api_client.post(
            f"/api/v1/food-logs/{log_id}/acknowledge",
            headers=_hdr(athlete["access_token"]),
        )
        assert bad_ack.status_code == 409

        # 3. Athlete confirms with clarification QA -> DIETITIAN_REVIEW
        confirm_res = await api_client.patch(
            f"/api/v1/food-logs/{log_id}/confirm",
            headers=_hdr(athlete["access_token"]),
            json={
                "athlete_confirmed_items": [
                    {
                        "food_item_id": str(KAPRAO_ID),
                        "portion_g": 320,
                        "unit_label": "1 จาน",
                        "servings_count": 1,
                    }
                ],
            },
        )
        assert confirm_res.status_code == 200
        confirmed = confirm_res.json()
        assert confirmed["workflow_status"] == "DIETITIAN_REVIEW"
        assert confirmed["ai_raw_output"] == ai_snapshot
        confirmed_snapshot = confirmed["athlete_confirmed_items"]

        # 4. Coach CANNOT access review queue
        coach_queue = await api_client.get(
            "/api/v1/nutrition/review-queue",
            headers=_hdr(coach["access_token"]),
        )
        assert coach_queue.status_code == 403

        # 5. Dietitian sees log in review queue
        queue_res = await api_client.get(
            "/api/v1/nutrition/review-queue",
            headers=_hdr(dietitian["access_token"]),
        )
        assert queue_res.status_code == 200
        assert any(q["id"] == str(log_id) for q in queue_res.json())

        # 6. Dietitian verifies with edited portions (+180g rice) & sends feedback
        verify_res = await api_client.post(
            f"/api/v1/food-logs/{log_id}/verify",
            headers=_hdr(dietitian["access_token"]),
            json={
                "verified_items": [
                    {
                        "food_item_id": str(KAPRAO_ID),
                        "portion_g": 320,
                        "unit_label": "1 จาน",
                    },
                    {
                        "food_item_id": str(RICE_ID),
                        "portion_g": 180,
                        "unit_label": "3 ทัพพี",
                    },
                ],
                "feedback_note": "เพิ่มข้าวสวยอีก 1 ทัพพีหลังซ้อมหนักครับ",
            },
        )
        assert verify_res.status_code == 200, verify_res.text
        verified = verify_res.json()
        assert verified["workflow_status"] == "FEEDBACK_SENT"
        assert verified["is_clinically_verified"] is True
        # 3-Layer Immutability checks!
        assert verified["ai_raw_output"] == ai_snapshot
        assert verified["athlete_confirmed_items"] == confirmed_snapshot
        assert len(verified["verified_items"]) == 2
        # Deterministic totals: 537.60 + (130 * 1.8 = 234.00) = 771.60
        assert Decimal(verified["total_kcal"]) == Decimal("771.60")

        # 7. Linked chat message was created automatically
        msgs_res = await api_client.get(
            f"/api/v1/athletes/{ATH_001_ID}/messages",
            headers=_hdr(athlete["access_token"]),
        )
        assert msgs_res.status_code == 200
        assert any(
            m["linked_entity_type"] == "FOOD_LOG"
            and m["linked_entity_id"] == str(log_id)
            for m in msgs_res.json()
        )

        # 8. Athlete acknowledges -> ATHLETE_ACKNOWLEDGED
        ack_res = await api_client.post(
            f"/api/v1/food-logs/{log_id}/acknowledge",
            headers=_hdr(athlete["access_token"]),
        )
        assert ack_res.status_code == 200
        assert ack_res.json()["workflow_status"] == "ATHLETE_ACKNOWLEDGED"
        assert ack_res.json()["acknowledged_at"] is not None
    finally:
        if log_id is not None:
            await owner_session.execute(
                delete(Message).where(Message.linked_entity_id == log_id)
            )
            await owner_session.execute(
                delete(AuditLog).where(AuditLog.entity_id == log_id)
            )
            await owner_session.execute(delete(FoodLog).where(FoodLog.id == log_id))
            await owner_session.commit()


async def test_blind_calorie_masking_for_portion_blocks(
    api_client: AsyncClient, owner_session
):
    """Ensure format_food_log_response hides kcal for PORTION_BLOCKS & macros for ADHERENCE_ONLY."""
    from datetime import date
    from app.models import AthleteProfile
    from app.modules.nutrition.service import format_food_log_response

    ath_pb = AthleteProfile(
        id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        athlete_code="BLIND-001",
        date_of_birth=date(2005, 1, 1),
        biological_sex="FEMALE",
        nutrition_display_mode="PORTION_BLOCKS",
    )
    ath_ao = AthleteProfile(
        id=uuid.uuid4(),
        organization_id=ath_pb.organization_id,
        athlete_code="BLIND-002",
        date_of_birth=date(2005, 1, 1),
        biological_sex="FEMALE",
        nutrition_display_mode="ADHERENCE_ONLY",
    )
    log = FoodLog(
        id=uuid.uuid4(),
        organization_id=ath_pb.organization_id,
        athlete_id=ath_pb.id,
        log_date=date.today(),
        logged_at=date.today(),
        meal_slot="LUNCH",
        input_method="DB_SEARCH",
        workflow_status="DIETITIAN_REVIEW",
        is_clinically_verified=False,
        total_kcal=Decimal("500.00"),
        total_pro_g=Decimal("32.00"),
        total_cho_g=Decimal("60.00"),
        total_fat_g=Decimal("12.00"),
        total_sodium_mg=Decimal("400.00"),
        athlete_confirmed_items=[
            {"name_th": "ข้าวสวย", "kcal": 200, "protein_g": 4, "portion_g": 150}
        ],
    )
    pb_resp = format_food_log_response(log, viewer_role="ATHLETE", athlete=ath_pb)
    assert pb_resp.total_kcal is None
    assert "kcal" not in pb_resp.athlete_confirmed_items[0]
    assert pb_resp.total_pro_g == Decimal("32.00")

    ao_resp = format_food_log_response(log, viewer_role="ATHLETE", athlete=ath_ao)
    assert ao_resp.total_kcal is None
    assert ao_resp.total_pro_g is None
    assert ao_resp.total_cho_g is None
    assert "protein_g" not in ao_resp.athlete_confirmed_items[0]

    # Dietitian always sees full macros
    d_resp = format_food_log_response(log, viewer_role="SPORTS_DIETITIAN", athlete=ath_ao)
    assert d_resp.total_kcal == Decimal("500.00")
