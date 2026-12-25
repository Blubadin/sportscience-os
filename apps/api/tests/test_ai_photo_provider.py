"""Sending meals to an external AI provider: privacy, limits and failure handling."""

import asyncio
import base64
import json
import logging
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO

import httpx
import pytest
import redis.asyncio as aioredis
from httpx import AsyncClient
from PIL import Image
from pydantic import ValidationError
from sqlalchemy import delete, select, update

from app.core import storage
from app.core.config import Settings, settings
from app.core.consent import is_adult
from app.core.database import app_engine
from app.models import AthleteProfile, AuditLog, DataConsent, FoodLog, Message, StreakEvent
from app.modules.ai_intelligence import food_recognition
from app.modules.ai_intelligence.vlm_adapter import (
    DetectedFoodItem,
    GeminiVLMAdapter,
    VLMAdapter,
    VLMDecompositionResult,
    VLMError,
)

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")
LOGS_URL = f"/api/v1/athletes/{ATH_001_ID}/food-logs"
NOTE = "ข้าวขาหมู PRIVATE-NOTE"
KEY = "test-key-not-real"


def _photo() -> bytes:
    out = BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "PrivatePhoneMaker"
    Image.new("RGB", (640, 480), "orange").save(out, "JPEG", exif=exif)
    return out.getvalue()


# --- Gemini adapter (HTTP is simulated; nothing leaves the machine) -------------------

ANSWER = {
    "is_food": True,
    "detected_items": [
        {
            "label_th": "ข้าวมันไก่",
            "food_key": "F2",
            "cooking_method": "BOILED",
            "estimated_grams": 300,
            "household_unit": "1 จาน",
            "confidence": 0.9,
        }
    ],
    "clarification_questions": [],
    "overall_confidence": 0.9,
}


def _reply(answer=ANSWER, **candidate) -> httpx.Response:
    text = answer if isinstance(answer, str) else json.dumps(answer)
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": "thinking", "thought": True}, {"text": text}]},
                    **candidate,
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 1500,
                "candidatesTokenCount": 200,
                "thoughtsTokenCount": 50,
            },
        },
    )


def _gemini(handler, timeout=5.0) -> GeminiVLMAdapter:
    adapter = GeminiVLMAdapter(
        KEY, "test-model", timeout_seconds=timeout, transport=httpx.MockTransport(handler)
    )
    adapter.RETRY_DELAY_SECONDS = 0
    return adapter


async def _decompose(adapter: VLMAdapter) -> VLMDecompositionResult:
    return await adapter.decompose_meal(
        meal_slot="LUNCH", raw_text=NOTE, photo_jpeg=b"JPEGBYTES", catalog={"F2": "ข้าวมันไก่"}
    )


async def test_gemini_receives_image_bytes_and_key_stays_out_of_url_and_logs(caplog):
    caplog.set_level(logging.DEBUG)
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return _reply()

    result = await _decompose(_gemini(handler))
    assert (result.provider, result.model) == ("gemini", "test-model")
    assert (result.input_tokens, result.output_tokens) == (1500, 250)
    assert result.detected_items[0].food_key == "F2"

    (request,) = seen
    assert request.headers["x-goog-api-key"] == KEY and KEY not in str(request.url)
    body = json.loads(request.content)
    image, text = body["contents"][0]["parts"]
    assert base64.b64decode(image["inlineData"]["data"]) == b"JPEGBYTES"
    assert json.loads(text["text"])["ATHLETE NOTE"] == NOTE
    assert body["store"] is False
    assert KEY not in caplog.text and "PRIVATE-NOTE" not in caplog.text


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"candidates": ["odd"]}),
        httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}),
        _reply(finishReason="MAX_TOKENS"),
        _reply('{"is_food": tr'),
        _reply({**ANSWER, "overall_confidence": 7}),
        _reply({**ANSWER, "detected_items": [{**ANSWER["detected_items"][0], "estimated_grams": -1}]}),
    ],
)
async def test_gemini_bad_answers_are_invalid_response(response):
    with pytest.raises(VLMError) as exc:
        await _decompose(_gemini(lambda _r: response))
    assert exc.value.reason == "invalid_response"


async def test_validation_error_does_not_quote_model_output():
    with pytest.raises(VLMError) as exc:
        await _decompose(_gemini(lambda _r: _reply({**ANSWER, "is_food": "PRIVATE-NOTE"})))
    assert "PRIVATE-NOTE" not in str(exc.value)
    assert exc.value.__suppress_context__


@pytest.mark.parametrize(
    "statuses,calls,ok",
    [([503, 200], 2, True), ([429, 429], 2, False), ([400], 1, False), ([403], 1, False)],
)
async def test_gemini_retries_once_only_when_it_may_help(statuses, calls, ok):
    queue = list(statuses)
    made = []

    def handler(_request):
        made.append(1)
        code = queue.pop(0)
        return _reply() if code == 200 else httpx.Response(code)

    if ok:
        await _decompose(_gemini(handler))
    else:
        with pytest.raises(VLMError) as exc:
            await _decompose(_gemini(handler))
        assert exc.value.reason == "unavailable"
    assert len(made) == calls


async def test_gemini_timeout_covers_the_whole_call():
    async def slow(_request):
        await asyncio.sleep(5)

    with pytest.raises(VLMError) as exc:
        await _decompose(_gemini(slow, timeout=0.05))
    assert exc.value.reason == "timeout"


# --- Settings -------------------------------------------------------------------------


def test_settings_fail_closed_and_hide_secrets():
    fresh = {"_env_file": None}
    assert Settings.model_fields["ai_photo_enabled"].default is False
    with pytest.raises(ValidationError) as exc:
        Settings(ai_provider="gemini", gemini_api_key="", jwt_secret_key="SECRET-JWT", **fresh)
    assert "SECRET-JWT" not in str(exc.value)
    with pytest.raises(ValidationError):
        Settings(app_env="production", ai_photo_enabled=True, ai_provider="mock", **fresh)
    with pytest.raises(ValidationError):
        Settings(ai_provider="unknown", **fresh)
    good = Settings(ai_provider="GEMINI", gemini_api_key=KEY, **fresh)
    assert good.ai_provider == "gemini" and KEY not in repr(good)


# --- Endpoint -------------------------------------------------------------------------


class SpyVLM(VLMAdapter):
    provider = "spy"
    model = "spy-1"

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.error: VLMError | None = None
        self.during = None
        self.result = VLMDecompositionResult(
            detected_items=[
                DetectedFoodItem(label_th="ข้าวสวย", estimated_grams=100, confidence=0.95)
            ],
            overall_confidence=0.95,
            provider="spy",
            model="spy-1",
            input_tokens=11,
            output_tokens=7,
        )

    async def decompose_meal(self, **kwargs) -> VLMDecompositionResult:
        self.calls.append(kwargs)
        if self.during:
            await self.during()
        if self.error:
            raise self.error
        return self.result


@pytest.fixture
def vlm(monkeypatch) -> SpyVLM:
    spy = SpyVLM()
    monkeypatch.setattr(food_recognition, "get_vlm_adapter", lambda: spy)
    return spy


@pytest.fixture
def photo_store(monkeypatch) -> dict[str, bytes]:
    objects: dict[str, bytes] = {}
    real = storage._get_s3_client()

    class S3:
        def get_object(self, *, Bucket, Key):
            if Key not in objects:
                raise storage.ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
            return {"Body": BytesIO(objects[Key])}

        generate_presigned_url = staticmethod(real.generate_presigned_url)

    monkeypatch.setattr(storage, "_get_s3_client", lambda: S3())
    return objects


async def _login(client: AsyncClient, who="athlete1") -> dict[str, str]:
    res = await client.post(
        "/api/v1/auth/login", json={"email": f"{who}@kasem-demo.local", "password": DEMO_PASS}
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture
async def meal(api_client: AsyncClient, owner_session, photo_store):
    """A submitted meal with a photo that still carries metadata (stored before PR 1)."""
    hdr = await _login(api_client)
    key = f"{ORG_A_ID}/athletes/{ATH_001_ID}/meals/{uuid.uuid4().hex}.jpg"
    photo_store[key] = _photo()
    res = await api_client.post(
        LOGS_URL,
        headers=hdr,
        json={"meal_slot": "LUNCH", "input_method": "PHOTO", "photo_keys": [key],
              "raw_athlete_input": NOTE},
    )
    assert res.status_code == 201, res.text
    log_id = uuid.UUID(res.json()["id"])

    class Meal:
        id = log_id
        photo_key = key

        async def analyze(self) -> httpx.Response:
            return await api_client.post(f"/api/v1/ai/food-logs/{log_id}/analyze", headers=hdr)

        async def row(self) -> FoodLog:
            return (
                await owner_session.execute(
                    select(FoodLog)
                    .where(FoodLog.id == log_id)
                    .execution_options(populate_existing=True)
                )
            ).scalar_one()

        async def audits(self) -> list[AuditLog]:
            return list(
                (
                    await owner_session.execute(
                        select(AuditLog)
                        .where(AuditLog.entity_id == log_id)
                        .order_by(AuditLog.created_at)
                    )
                ).scalars()
            )

    yield Meal()
    await owner_session.rollback()
    await owner_session.execute(delete(Message).where(Message.linked_entity_id == log_id))
    await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id == log_id))
    await owner_session.execute(delete(StreakEvent).where(StreakEvent.ref_entity_id == log_id))
    await owner_session.execute(delete(FoodLog).where(FoodLog.id == log_id))
    await owner_session.commit()


@pytest.fixture
async def consent(owner_session):
    """Change the athlete's active consent, then restore it."""
    row = (
        await owner_session.execute(
            select(DataConsent)
            .where(DataConsent.athlete_id == ATH_001_ID, DataConsent.revoked_at.is_(None))
            .order_by(DataConsent.consented_at.desc())
            .limit(1)
        )
    ).scalar_one()
    consent_id, version = row.id, row.consent_version

    async def change(**values) -> None:
        await owner_session.execute(
            update(DataConsent).where(DataConsent.id == consent_id).values(**values)
        )
        await owner_session.commit()

    yield change
    await owner_session.rollback()
    await change(consent_version=version, allow_ai_food_processing=True, revoked_at=None)


async def test_provider_gets_clean_photo_without_identity_and_is_audited(
    meal, vlm, owner_session
):
    connections: list[int] = []

    async def during():
        connections.append(app_engine.pool.checkedout())

    vlm.during = during
    res = await meal.analyze()
    assert res.status_code == 200, res.text
    assert Decimal(res.json()["total_kcal"]) == Decimal("130.00")
    assert res.json()["is_clinically_verified"] is False

    (sent,) = vlm.calls
    assert set(sent) == {"meal_slot", "raw_text", "photo_jpeg", "catalog"}
    assert sent["photo_jpeg"].startswith(b"\xff\xd8")
    assert b"PrivatePhoneMaker" not in sent["photo_jpeg"]
    assert "ข้าวสวยหอมมะลิ" in sent["catalog"].values()
    assert not any("ดิบ" in name for name in sent["catalog"].values())
    text = json.dumps({**sent, "photo_jpeg": None}, ensure_ascii=False)
    for private in ("ATH-2026-001", str(ATH_001_ID), str(ORG_A_ID), str(meal.id), "2004-05-12"):
        assert private not in text
    assert connections == [0]  # no database connection is held while the AI works

    audits = await meal.audits()
    assert [a.action for a in audits] == ["AI_FOOD_ANALYSIS_SENT", "AI_FOOD_ANALYSIS_RECEIVED"]
    assert audits[0].after_state == {
        "provider": "spy", "model": "spy-1", "photo": True, "note": True,
    }
    assert audits[1].after_state["input_tokens"] == 11
    assert "PRIVATE-NOTE" not in json.dumps([a.after_state for a in audits])


async def test_switch_off_age_and_old_consent_block_before_sending(
    meal, vlm, consent, owner_session, monkeypatch
):
    monkeypatch.setattr(settings, "ai_photo_enabled", False)
    assert (await meal.analyze()).status_code == 503
    monkeypatch.setattr(settings, "ai_photo_enabled", True)

    await consent(consent_version="PDPA-v1.0")  # never named an external recipient
    assert (await meal.analyze()).status_code == 403
    await consent(consent_version="PDPA-v1.1", allow_ai_food_processing=False)
    assert (await meal.analyze()).status_code == 403
    await consent(allow_ai_food_processing=True)

    set_dob = update(AthleteProfile).where(AthleteProfile.id == ATH_001_ID)
    try:
        await owner_session.execute(set_dob.values(date_of_birth=date.today()))
        await owner_session.commit()
        res = await meal.analyze()
        assert res.status_code == 403 and "18" in res.text
    finally:
        await owner_session.execute(set_dob.values(date_of_birth=date(2004, 5, 12)))
        await owner_session.commit()
    assert vlm.calls == [] and await meal.audits() == []


async def test_consent_withdrawn_while_waiting_stores_nothing(meal, vlm, consent):
    async def withdraw():
        await consent(revoked_at=datetime.now(timezone.utc))

    vlm.during = withdraw
    assert (await meal.analyze()).status_code == 403
    row = await meal.row()
    assert row.workflow_status == "SUBMITTED" and row.ai_raw_output is None


async def test_double_tap_sends_once(meal, vlm):
    started, finish = asyncio.Event(), asyncio.Event()

    async def wait():
        started.set()
        await finish.wait()

    vlm.during = wait
    first = asyncio.create_task(meal.analyze())
    await asyncio.wait_for(started.wait(), 10)
    try:
        second = await asyncio.wait_for(meal.analyze(), 10)
    finally:
        finish.set()
    assert second.status_code == 409
    assert (await first).status_code == 200
    assert (await meal.analyze()).status_code == 409  # already analyzed
    assert len(vlm.calls) == 1


@pytest.mark.parametrize(
    "reason,code", [("unavailable", 503), ("timeout", 504), ("invalid_response", 502)]
)
async def test_provider_failure_keeps_log_usable(meal, vlm, reason, code):
    vlm.error = VLMError(reason, "x")
    assert (await meal.analyze()).status_code == code
    row = await meal.row()
    assert row.workflow_status == "SUBMITTED" and row.ai_raw_output is None
    assert (await meal.audits())[-1].after_state == {"reason": reason}
    vlm.error = None
    assert (await meal.analyze()).status_code == 200  # the lock was released


async def test_photo_without_food_and_missing_photo(meal, vlm, photo_store):
    vlm.result = VLMDecompositionResult(is_food=False, detected_items=[], overall_confidence=0.9)
    assert (await meal.analyze()).status_code == 422
    assert (await meal.row()).workflow_status == "SUBMITTED"
    photo_store.clear()
    assert (await meal.analyze()).status_code == 404
    assert len(vlm.calls) == 1


@pytest.fixture
async def clean_quota():
    async def clear():
        async with aioredis.from_url(settings.redis_url) as client:
            keys = [k async for k in client.scan_iter(f"ai:quota:{{{ORG_A_ID}}}:*")]
            if keys:
                await client.delete(*keys)

    await clear()
    yield
    await clear()


@pytest.mark.parametrize("limit", ["ai_daily_limit_per_athlete", "ai_daily_limit_per_org"])
async def test_daily_quota_and_refund(meal, vlm, clean_quota, monkeypatch, limit):
    monkeypatch.setattr(settings, limit, 1)
    vlm.error = VLMError("unavailable", "x")
    assert (await meal.analyze()).status_code == 503
    vlm.error = VLMError("timeout", "x")  # refunded above, so this attempt is allowed
    assert (await meal.analyze()).status_code == 504
    assert (await meal.analyze()).status_code == 429
    assert len(vlm.calls) == 2


async def test_redis_down_never_calls_ai(meal, vlm, monkeypatch):
    monkeypatch.setattr(settings, "redis_url", "redis://127.0.0.1:1/0")
    assert (await meal.analyze()).status_code == 503
    assert vlm.calls == []


async def test_catalog_choice_is_checked_by_the_server(meal, vlm):
    def item(label, key, confidence):
        return DetectedFoodItem(
            label_th=label, food_key=key, estimated_grams=100, confidence=confidence
        )

    async def answer():
        catalog = {name: key for key, name in vlm.calls[-1]["catalog"].items()}
        vlm.result.detected_items = [
            item("ข้าวไข่ฟู", catalog["ข้าวไข่เจียว"], 0.9),
            item("ข้าวหมูกรอบ", catalog["ข้าวหมูแดง"], 0.4),
            item("เมนูลึกลับ", "F99999", 0.9),
        ]

    vlm.during = answer
    body = (await meal.analyze()).json()
    ai = body["ai_raw_output"]
    assert [m["name_th"] for m in ai["matched_items"]] == ["ข้าวไข่เจียว"]
    unsure, unknown = ai["unmatched_items"]
    assert unsure["suggestions"][0]["name_th"] == "ข้าวหมูแดง"
    assert unknown["label_th"] == "เมนูลึกลับ"
    assert body["workflow_status"] == "NEEDS_CLARIFICATION"


# --- Adults only, and consent defaults ------------------------------------------------


def test_adult_boundary():
    assert is_adult(date(2008, 12, 25), date(2026, 12, 25))
    assert not is_adult(date(2008, 12, 26), date(2026, 12, 25))
    assert not is_adult(date(2008, 2, 29), date(2026, 2, 28))


async def test_minor_cannot_be_registered(api_client: AsyncClient):
    res = await api_client.post(
        "/api/v1/athletes",
        headers=await _login(api_client, "admin"),
        json={"athlete_code": f"MINOR-{uuid.uuid4().hex[:6]}",
              "date_of_birth": f"{date.today().year - 10}-01-01", "biological_sex": "FEMALE"},
    )
    assert res.status_code == 422 and "18" in res.text


def test_ai_consent_is_opt_in():
    from app.modules.iam.schemas import ConsentCreateRequest

    default = ConsentCreateRequest()
    assert default.allow_ai_food_processing is False
    assert default.consent_version == "PDPA-v1.1"
