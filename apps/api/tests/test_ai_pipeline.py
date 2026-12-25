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


async def _snapshot_log(owner_session, log_id: uuid.UUID) -> dict:
    owner_session.expire_all()
    row = await owner_session.get(FoodLog, log_id)
    assert row is not None
    return {
        "is_clinically_verified": row.is_clinically_verified,
        "verified_items": row.verified_items,
        "athlete_confirmed_items": row.athlete_confirmed_items,
        "ai_raw_output": row.ai_raw_output,
        "total_kcal": str(row.total_kcal),
        "workflow_status": row.workflow_status,
        "reviewed_by": str(row.reviewed_by) if row.reviewed_by else None,
    }


async def _cleanup_ai_test_log(owner_session, log_id: uuid.UUID | None) -> None:
    if log_id is None:
        return
    from app.models import AuditLog, Message, StreakEvent

    await owner_session.execute(delete(Message).where(Message.linked_entity_id == log_id))
    await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == log_id))
    await owner_session.execute(delete(StreakEvent).where(StreakEvent.ref_entity_id == log_id))
    await owner_session.execute(delete(FoodLog).where(FoodLog.id == log_id))
    await owner_session.commit()


async def test_b_ai_cannot_overwrite_verified_or_acknowledged_or_reanalyze(
    api_client: AsyncClient, owner_session
):
    RICE_ID = uuid.uuid5(SEED_NS, "food-rice-jasmine-cooked")
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    dietitian = await _login(api_client, "dietitian@kasem-demo.local")
    log_id: uuid.UUID | None = None

    try:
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

        # 5. clarify while SUBMITTED -> 409
        bad_clarify = await api_client.post(
            f"/api/v1/ai/food-logs/{log_id}/clarify",
            headers=_hdr(athlete["access_token"]),
            json={"portion_consumed": 0.5, "oil_usage_fat_delta_g": 0.0},
        )
        assert bad_clarify.status_code == 409, bad_clarify.text
        assert (await _snapshot_log(owner_session, log_id))["workflow_status"] == "SUBMITTED"

        # 1. Normal flow: analyze -> clarify -> verify
        ai_res = await api_client.post(
            f"/api/v1/ai/food-logs/{log_id}/analyze",
            headers=_hdr(athlete["access_token"]),
        )
        assert ai_res.status_code == 200, ai_res.text
        first_ai_output = (await _snapshot_log(owner_session, log_id))["ai_raw_output"]

        # 4. Second analyze -> 409 and ai_raw_output unchanged
        ai_res_2 = await api_client.post(
            f"/api/v1/ai/food-logs/{log_id}/analyze",
            headers=_hdr(athlete["access_token"]),
        )
        assert ai_res_2.status_code == 409, ai_res_2.text
        assert (await _snapshot_log(owner_session, log_id))["ai_raw_output"] == first_ai_output

        clarify_res = await api_client.post(
            f"/api/v1/ai/food-logs/{log_id}/clarify",
            headers=_hdr(athlete["access_token"]),
            json={"portion_consumed": 0.5, "oil_usage_fat_delta_g": 10.0},
        )
        assert clarify_res.status_code == 200, clarify_res.text

        verify_res = await api_client.post(
            f"/api/v1/food-logs/{log_id}/verify",
            headers=_hdr(dietitian["access_token"]),
            json={
                "verified_items": [
                    {
                        "food_item_id": str(RICE_ID),
                        "portion_g": 120,
                        "unit_label": "2 ทัพพี",
                        "servings_count": 2.0,
                    }
                ],
                "feedback_note": "รับรองแล้ว",
            },
        )
        assert verify_res.status_code == 200, verify_res.text
        verified_snap = await _snapshot_log(owner_session, log_id)
        assert verified_snap["is_clinically_verified"] is True
        assert verified_snap["workflow_status"] == "FEEDBACK_SENT"

        # 2. After FEEDBACK_SENT: clarify and analyze return 409, zero DB changes
        assert (
            await api_client.post(
                f"/api/v1/ai/food-logs/{log_id}/clarify",
                headers=_hdr(athlete["access_token"]),
                json={"portion_consumed": 1.0, "oil_usage_fat_delta_g": 20.0},
            )
        ).status_code == 409
        assert (
            await api_client.post(
                f"/api/v1/ai/food-logs/{log_id}/analyze",
                headers=_hdr(athlete["access_token"]),
            )
        ).status_code == 409
        assert await _snapshot_log(owner_session, log_id) == verified_snap

        # 3. After ATHLETE_ACKNOWLEDGED: clarify and analyze return 409, zero DB changes
        ack_res = await api_client.post(
            f"/api/v1/food-logs/{log_id}/acknowledge",
            headers=_hdr(athlete["access_token"]),
        )
        assert ack_res.status_code == 200, ack_res.text
        ack_snap = await _snapshot_log(owner_session, log_id)
        assert ack_snap["workflow_status"] == "ATHLETE_ACKNOWLEDGED"

        assert (
            await api_client.post(
                f"/api/v1/ai/food-logs/{log_id}/clarify",
                headers=_hdr(athlete["access_token"]),
                json={"portion_consumed": 1.5, "oil_usage_fat_delta_g": 0.0},
            )
        ).status_code == 409
        assert (
            await api_client.post(
                f"/api/v1/ai/food-logs/{log_id}/analyze",
                headers=_hdr(athlete["access_token"]),
            )
        ).status_code == 409
        assert await _snapshot_log(owner_session, log_id) == ack_snap
    finally:
        await _cleanup_ai_test_log(owner_session, log_id)


async def test_b_concurrent_verify_during_vlm_blocks_overwrite(
    api_client: AsyncClient, owner_session, app_session
):
    from fastapi import HTTPException
    from sqlalchemy import update

    from app.core.database import set_tenant_context
    from app.core.rbac import CurrentUser
    from app.modules.ai_intelligence.food_recognition import analyze_food_log
    from app.modules.ai_intelligence.vlm_adapter import (
        DetectedFoodItem,
        VLMAdapter,
        VLMDecompositionResult,
    )

    ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
    ATH_USER_ID = uuid.uuid5(SEED_NS, "user-athlete-1")
    DIETITIAN_ID = uuid.uuid5(SEED_NS, "user-dietitian-a")
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    log_id: uuid.UUID | None = None

    try:
        create_res = await api_client.post(
            f"/api/v1/athletes/{ATH_001_ID}/food-logs",
            headers=_hdr(athlete["access_token"]),
            json={"meal_slot": "DINNER", "input_method": "PHOTO", "raw_athlete_input": "ข้าวสวย", "items": []},
        )
        assert create_res.status_code == 201
        log_id = uuid.UUID(create_res.json()["id"])

        class RacingVLMAdapter(VLMAdapter):
            async def decompose_meal(self, *, meal_slot, raw_text=None, photo_url=None):
                # Simulate dietitian verifying this log while VLM is running
                await owner_session.execute(
                    update(FoodLog)
                    .where(FoodLog.id == log_id)
                    .values(
                        workflow_status="FEEDBACK_SENT",
                        is_clinically_verified=True,
                        reviewed_by=DIETITIAN_ID,
                        total_kcal=Decimal("136.00"),
                    )
                )
                await owner_session.commit()
                return VLMDecompositionResult(
                    detected_items=[
                        DetectedFoodItem(
                            label_th="ข้าวสวยหอมมะลิ",
                            estimated_grams=180,
                            confidence=0.95,
                        )
                    ],
                    overall_confidence=0.95,
                    provider="racing-mock",
                )

        current_user = CurrentUser(
            id=ATH_USER_ID,
            organization_id=ORG_A_ID,
            email="athlete1@kasem-demo.local",
            full_name="Athlete 1",
            role="ATHLETE",
        )
        await set_tenant_context(app_session, ORG_A_ID, ATH_USER_ID, "ATHLETE")
        exc_raised = None
        try:
            await analyze_food_log(app_session, current_user, log_id, adapter=RacingVLMAdapter())
        except HTTPException as exc:
            exc_raised = exc
        finally:
            await app_session.rollback()

        assert exc_raised is not None and exc_raised.status_code == 409
        snap = await _snapshot_log(owner_session, log_id)
        assert snap["is_clinically_verified"] is True
        assert snap["workflow_status"] == "FEEDBACK_SENT"
        assert snap["total_kcal"] == "136.00"
        assert snap["ai_raw_output"] is None
    finally:
        await app_session.rollback()
        await _cleanup_ai_test_log(owner_session, log_id)


async def test_b_ai_consent_disabled_returns_403_without_calling_vlm(
    api_client: AsyncClient, owner_session, app_session
):
    from fastapi import HTTPException
    from sqlalchemy import desc, select, update

    from app.core.database import set_tenant_context
    from app.core.rbac import CurrentUser
    from app.models import DataConsent
    from app.modules.ai_intelligence.food_recognition import analyze_food_log
    from app.modules.ai_intelligence.vlm_adapter import VLMAdapter, VLMDecompositionResult

    ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
    ATH_USER_ID = uuid.uuid5(SEED_NS, "user-athlete-1")
    athlete = await _login(api_client, "athlete1@kasem-demo.local")
    active_consent = (
        await owner_session.execute(
            select(DataConsent)
            .where(DataConsent.athlete_id == ATH_001_ID, DataConsent.revoked_at.is_(None))
            .order_by(desc(DataConsent.consented_at))
            .limit(1)
        )
    ).scalar_one()
    consent_id = active_consent.id
    original_allow_ai = active_consent.allow_ai_food_processing
    log_id: uuid.UUID | None = None

    try:
        create_res = await api_client.post(
            f"/api/v1/athletes/{ATH_001_ID}/food-logs",
            headers=_hdr(athlete["access_token"]),
            json={"meal_slot": "LUNCH", "input_method": "PHOTO", "raw_athlete_input": "ข้าวสวย", "items": []},
        )
        assert create_res.status_code == 201
        log_id = uuid.UUID(create_res.json()["id"])

        await owner_session.execute(
            update(DataConsent)
            .where(DataConsent.id == consent_id)
            .values(allow_ai_food_processing=False)
        )
        await owner_session.commit()

        class SpyVLMAdapter(VLMAdapter):
            def __init__(self):
                self.called = False

            async def decompose_meal(self, *, meal_slot, raw_text=None, photo_url=None):
                self.called = True
                return VLMDecompositionResult(detected_items=[], overall_confidence=0.9, provider="spy")

        spy = SpyVLMAdapter()
        current_user = CurrentUser(
            id=ATH_USER_ID,
            organization_id=ORG_A_ID,
            email="athlete1@kasem-demo.local",
            full_name="Athlete 1",
            role="ATHLETE",
        )
        await set_tenant_context(app_session, ORG_A_ID, ATH_USER_ID, "ATHLETE")
        exc_raised = None
        try:
            await analyze_food_log(app_session, current_user, log_id, adapter=spy)
        except HTTPException as exc:
            exc_raised = exc
        finally:
            await app_session.rollback()

        assert exc_raised is not None and exc_raised.status_code == 403
        assert spy.called is False
    finally:
        await app_session.rollback()
        await owner_session.execute(
            update(DataConsent)
            .where(DataConsent.id == consent_id)
            .values(allow_ai_food_processing=original_allow_ai)
        )
        await owner_session.commit()
        await _cleanup_ai_test_log(owner_session, log_id)
