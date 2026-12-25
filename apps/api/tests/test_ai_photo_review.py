"""Athlete review of an AI result: fixed questions, preview, notes and masking."""

import uuid
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, update

from app.core.config import settings
from app.models import AthleteProfile, AuditLog, DataConsent, FoodLog, Message, StreakEvent
from app.modules.ai_intelligence import food_recognition
from app.modules.ai_intelligence.vlm_adapter import (
    DetectedFoodItem,
    VLMAdapter,
    VLMDecompositionResult,
)
from app.modules.nutrition.clarification import (
    apply_clarification_answers,
    build_clarification_questions,
)

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ATH_ID = uuid.uuid5(SEED_NS, "ath-001")
UNKNOWN = "เมนูลึกลับ"
OILY = {"question_id": "oil_usage", "option_index": 2}
UNSURE = {"question_id": "oil_usage", "option_index": 3}
HALF = {"question_id": "portion_consumed", "option_index": 0}


def _item(label: str, method: str) -> dict:
    return {"label_th": label, "cooking_method": method}


def test_oil_is_only_asked_for_fried_food_and_always_has_the_same_effect():
    ids = lambda items: [q["id"] for q in build_clarification_questions(items)]  # noqa: E731
    assert ids([_item("แตงโม", "RAW")]) == ["portion_consumed"]
    assert ids([_item("ต้มยำ", "SOUP")]) == ["portion_consumed"]
    one = build_clarification_questions([_item("ไข่เจียว", "FRIED"), _item("ข้าว", "STEAMED")])
    assert [q["id"] for q in one] == ["oil_usage", "portion_consumed"]
    assert "ไข่เจียว" in one[0]["question_th"]
    assert [o["fat_delta_g"] for o in one[0]["options"]] == [-5.0, 0.0, 10.0, 0.0]
    two = build_clarification_questions([_item("ก", "FRIED"), _item("ข", "STIR_FRIED")])
    assert len(two) == 2 and "ก" not in two[0]["question_th"].split()


def test_oil_goes_to_the_fattiest_item_and_never_below_zero():
    items = [
        {"portion_g": 100, "kcal": 200, "fat_g": 3},
        {"portion_g": 100, "kcal": 130, "fat_g": 0.3},
    ]
    adjusted, totals = apply_clarification_answers(items, {"oil_usage_fat_delta_g": -5.0})
    assert adjusted[0]["fat_g"] == 0 and adjusted[0]["fat_adjustment_g"] == -3
    assert "fat_adjustment_g" not in adjusted[1]
    assert totals["total_kcal"] == Decimal("303.00")
    assert apply_clarification_answers([], {"oil_usage_fat_delta_g": 10.0})[0] == []


async def _login(client: AsyncClient, who: str) -> dict[str, str]:
    res = await client.post(
        "/api/v1/auth/login", json={"email": f"{who}@kasem-demo.local", "password": DEMO_PASS}
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture
async def athlete(api_client):
    return await _login(api_client, "athlete1")


@pytest.fixture
async def analyzed(api_client, owner_session, monkeypatch, athlete) -> dict:
    """AI found stir-fried rice (known) and one food that is not in the database."""

    class Stub(VLMAdapter):
        async def decompose_meal(self, **_):
            return VLMDecompositionResult(
                detected_items=[
                    DetectedFoodItem(
                        label_th="ข้าวสวย",
                        cooking_method="STIR_FRIED",
                        estimated_grams=100,
                        confidence=0.95,
                    ),
                    DetectedFoodItem(label_th=UNKNOWN, estimated_grams=80, confidence=0.9),
                ],
                overall_confidence=0.95,
            )

    monkeypatch.setattr(food_recognition, "get_vlm_adapter", lambda: Stub())
    created = await api_client.post(
        f"/api/v1/athletes/{ATH_ID}/food-logs",
        headers=athlete,
        json={"meal_slot": "LUNCH", "input_method": "PHOTO", "raw_athlete_input": "ทดสอบ"},
    )
    log_id = created.json()["id"]
    res = await api_client.post(f"/api/v1/ai/food-logs/{log_id}/analyze", headers=athlete)
    assert res.status_code == 200, res.text
    yield res.json()
    await owner_session.rollback()
    ref = uuid.UUID(log_id)
    await owner_session.execute(delete(Message).where(Message.linked_entity_id == ref))
    await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == ref))
    await owner_session.execute(delete(StreakEvent).where(StreakEvent.ref_entity_id == ref))
    await owner_session.execute(delete(FoodLog).where(FoodLog.id == ref))
    await owner_session.commit()


@pytest.fixture
async def display_mode(owner_session):
    stmt = update(AthleteProfile).where(AthleteProfile.id == ATH_ID)

    async def change(mode: str) -> None:
        await owner_session.execute(stmt.values(nutrition_display_mode=mode))
        await owner_session.commit()

    yield change
    await owner_session.rollback()
    await change("FULL_MACROS")


def _payload(log: dict, *answers: dict, **extra) -> dict:
    rice = log["ai_raw_output"]["matched_items"][0]
    return {
        "athlete_confirmed_items": [
            {"food_item_id": rice["food_item_id"], "portion_g": rice["portion_g"]}
        ],
        "clarification_answers": list(answers),
        **extra,
    }


async def test_preview_equals_confirm_and_stores_nothing(api_client, athlete, analyzed):
    url = f"/api/v1/food-logs/{analyzed['id']}"
    payload = _payload(analyzed, OILY, HALF)
    before = (await api_client.get(url, headers=athlete)).json()
    preview = await api_client.post(f"{url}/preview", headers=athlete, json=payload)
    assert preview.status_code == 200, preview.text
    assert (await api_client.get(url, headers=athlete)).json() == before
    confirmed = (await api_client.patch(f"{url}/confirm", headers=athlete, json=payload)).json()
    assert confirmed["athlete_confirmed_items"][0]["unit_label"] is None
    assert Decimal(preview.json()["total_kcal"]) == Decimal("110.00")  # 65 + 5 g oil
    for name, value in preview.json().items():
        assert Decimal(value) == Decimal(confirmed[name])
    again = await api_client.post(f"{url}/preview", headers=athlete, json=payload)
    assert again.status_code == 409


async def test_unsure_changes_nothing_but_is_recorded(api_client, athlete, analyzed):
    res = await api_client.patch(
        f"/api/v1/food-logs/{analyzed['id']}/confirm",
        headers=athlete,
        json=_payload(analyzed, UNSURE),
    )
    assert Decimal(res.json()["total_kcal"]) == Decimal("130.00")
    assert res.json()["clarification_qa"]["answers"][0]["answer"] == "ไม่แน่ใจ"


async def test_note_and_missing_food_reach_the_dietitian(api_client, athlete, analyzed):
    url = f"/api/v1/food-logs/{analyzed['id']}/confirm"
    bad = await api_client.patch(
        url, headers=athlete, json=_payload(analyzed, unresolved_foods=["แต่งขึ้นเอง"])
    )
    assert bad.status_code == 422
    res = await api_client.patch(
        url,
        headers=athlete,
        json=_payload(analyzed, athlete_note=" ใช้อกไก่ ", unresolved_foods=[UNKNOWN]),
    )
    assert res.status_code == 200, res.text
    assert res.json()["totals_incomplete"] is True
    queue = await api_client.get(
        "/api/v1/nutrition/review-queue", headers=await _login(api_client, "dietitian")
    )
    row = next(r for r in queue.json() if r["id"] == analyzed["id"])
    assert row["clarification_qa"] == {"note": "ใช้อกไก่", "unresolved_foods": [UNKNOWN]}


async def test_food_the_ai_imagined_does_not_leave_totals_incomplete(
    api_client, athlete, analyzed
):
    assert analyzed["totals_incomplete"] is True
    res = await api_client.patch(
        f"/api/v1/food-logs/{analyzed['id']}/confirm",
        headers=athlete,
        json=_payload(analyzed, unresolved_foods=[]),
    )
    assert res.json()["totals_incomplete"] is False


async def test_athlete_can_remove_every_ai_item(api_client, athlete, analyzed):
    res = await api_client.patch(
        f"/api/v1/food-logs/{analyzed['id']}/confirm",
        headers=athlete,
        json={"athlete_confirmed_items": [], "unresolved_foods": [UNKNOWN]},
    )
    assert res.json()["athlete_confirmed_items"] == []
    assert Decimal(res.json()["total_kcal"]) == 0
    assert res.json()["ai_raw_output"]["matched_items"]  # the AI layer is never rewritten


async def test_oil_survives_dietitian_verification(api_client, athlete, analyzed):
    url = f"/api/v1/food-logs/{analyzed['id']}"
    confirmed = (
        await api_client.patch(f"{url}/confirm", headers=athlete, json=_payload(analyzed, OILY))
    ).json()
    (item,) = confirmed["athlete_confirmed_items"]
    assert item["fat_adjustment_g"] == 10
    hdr = await _login(api_client, "dietitian")
    verified_item = {k: item[k] for k in ("food_item_id", "portion_g", "fat_adjustment_g")}
    too_much = await api_client.post(
        f"{url}/verify",
        headers=hdr,
        json={"verified_items": [{**verified_item, "fat_adjustment_g": 41}]},
    )
    assert too_much.status_code == 422
    res = await api_client.post(
        f"{url}/verify", headers=hdr, json={"verified_items": [verified_item]}
    )
    assert res.status_code == 200, res.text
    assert Decimal(res.json()["total_kcal"]) == Decimal(confirmed["total_kcal"]) == 220


async def test_athlete_cannot_send_their_own_oil_amount(api_client, athlete, analyzed):
    payload = _payload(analyzed)
    payload["athlete_confirmed_items"][0]["fat_adjustment_g"] = 40
    res = await api_client.patch(
        f"/api/v1/food-logs/{analyzed['id']}/confirm", headers=athlete, json=payload
    )
    assert Decimal(res.json()["total_kcal"]) == Decimal("130.00")


@pytest.mark.parametrize("mode", ["PORTION_BLOCKS", "ADHERENCE_ONLY"])
async def test_hidden_numbers_stay_hidden_everywhere(
    api_client, athlete, analyzed, display_mode, mode
):
    await display_mode(mode)
    url = f"/api/v1/food-logs/{analyzed['id']}"
    payload = _payload(analyzed, OILY)
    preview = (await api_client.post(f"{url}/preview", headers=athlete, json=payload)).json()
    search = await api_client.get("/api/v1/foods/search?q=ข้าวสวย", headers=athlete)
    confirmed = await api_client.patch(f"{url}/confirm", headers=athlete, json=payload)
    assert preview["total_kcal"] is None and search.json()[0]["energy_kcal"] is None
    assert '"kcal"' not in confirmed.text
    if mode == "ADHERENCE_ONLY":
        assert set(preview.values()) == {None}
        assert search.json()[0]["fat_g"] is None
        assert "fat_adjustment_g" not in confirmed.text and "fat_delta_g" not in confirmed.text
    else:
        assert preview["total_fat_g"] is not None and search.json()[0]["fat_g"] is not None
    staff = await api_client.get(
        "/api/v1/foods/search?q=ข้าวสวย", headers=await _login(api_client, "dietitian")
    )
    assert staff.json()[0]["energy_kcal"] is not None


async def test_photo_status_matches_what_analysis_would_do(
    api_client, athlete, owner_session, monkeypatch
):
    url = f"/api/v1/ai/athletes/{ATH_ID}/photo-status"

    async def current() -> str:
        return (await api_client.get(url, headers=athlete)).json()["status"]

    assert await current() == "AVAILABLE"
    consent_id = (
        await owner_session.execute(
            select(DataConsent.id)
            .where(DataConsent.athlete_id == ATH_ID, DataConsent.revoked_at.is_(None))
            .order_by(DataConsent.consented_at.desc())
            .limit(1)
        )
    ).scalar_one()
    stmt = update(DataConsent).where(DataConsent.id == consent_id)
    try:
        await owner_session.execute(stmt.values(consent_version="PDPA-v1.0"))
        await owner_session.commit()
        assert await current() == "CONSENT"
    finally:
        await owner_session.execute(stmt.values(consent_version="PDPA-v1.1"))
        await owner_session.commit()
    monkeypatch.setattr(settings, "ai_photo_enabled", False)
    assert await current() == "OFF"
    coach = await api_client.get(url, headers=await _login(api_client, "coach"))
    assert coach.status_code == 403
