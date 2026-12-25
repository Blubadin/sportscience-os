"""Photo storage, food matching and clarification rules the AI photo feature relies on."""

import uuid
from decimal import Decimal
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from botocore.exceptions import EndpointConnectionError
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import delete, select, update

from app.core import storage
from app.core.config import settings
from app.models import AthleteProfile, AuditLog, FoodLog, Message, StreakEvent
from app.modules.ai_intelligence import food_recognition
from app.modules.ai_intelligence.vlm_adapter import (
    ClarificationOption,
    ClarificationQuestion,
    DetectedFoodItem,
    VLMAdapter,
    VLMDecompositionResult,
)
from app.modules.communication.ws_manager import ws_manager

DEMO_PASS = "DemoPass!2026"
SEED_NS = uuid.UUID("a4b8f19c-2e57-4c11-9d2a-000000000001")
ORG_A_ID = uuid.uuid5(SEED_NS, "org-a")
ATH_001_ID = uuid.uuid5(SEED_NS, "ath-001")
ATH_002_ID = uuid.uuid5(SEED_NS, "ath-002")
RICE_ID = uuid.uuid5(SEED_NS, "food-rice-jasmine-cooked")
LOGS_URL = f"/api/v1/athletes/{ATH_001_ID}/food-logs"


async def _athlete(client: AsyncClient) -> dict[str, str]:
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": "athlete1@kasem-demo.local", "password": DEMO_PASS},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def _create(client: AsyncClient, hdr: dict[str, str], **extra) -> dict:
    res = await client.post(
        LOGS_URL,
        headers=hdr,
        json={
            "meal_slot": "LUNCH",
            "input_method": "PHOTO",
            "raw_athlete_input": "มื้อทดสอบ",
            "items": [],
            **extra,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.fixture
def created_logs() -> list[str]:
    return []


@pytest.fixture(autouse=True)
async def _cleanup(created_logs, owner_session):
    yield
    if not created_logs:
        return
    ids = [uuid.UUID(i) for i in created_logs]
    await owner_session.rollback()
    await owner_session.execute(delete(Message).where(Message.linked_entity_id.in_(ids)))
    await owner_session.execute(delete(AuditLog).where(AuditLog.entity_id.in_(ids)))
    await owner_session.execute(delete(StreakEvent).where(StreakEvent.ref_entity_id.in_(ids)))
    await owner_session.execute(delete(FoodLog).where(FoodLog.id.in_(ids)))
    await owner_session.commit()


class FakeS3:
    """Keeps objects in memory; URL signing uses the real (offline) boto3 signer."""

    def __init__(self, real) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail = False
        self._real = real

    def put_object(self, *, Bucket, Key, Body, ContentType):
        if self.fail:
            raise EndpointConnectionError(endpoint_url="http://storage")
        self.objects[Key] = Body

    def generate_presigned_url(self, *args, **kwargs):
        return self._real.generate_presigned_url(*args, **kwargs)


@pytest.fixture
def s3(monkeypatch) -> FakeS3:
    fake = FakeS3(storage._get_s3_client())
    monkeypatch.setattr(storage, "_get_s3_client", lambda: fake)
    return fake


def _stub_vlm(monkeypatch, *labels: str, questions=()) -> None:
    class Stub(VLMAdapter):
        async def decompose_meal(self, **_):
            return VLMDecompositionResult(
                detected_items=[
                    DetectedFoodItem(label_th=x, estimated_grams=100, confidence=0.95)
                    for x in labels
                ],
                clarification_questions=list(questions),
                overall_confidence=0.95,
                provider="stub",
            )

    monkeypatch.setattr(food_recognition, "get_vlm_adapter", lambda: Stub())


OIL = ClarificationQuestion(
    id="q-oil",
    question_th="มันแค่ไหน?",
    options=[
        ClarificationOption(label="ปกติ"),
        ClarificationOption(label="มันมาก", fat_delta_g=10),
    ],
)
PORTION = ClarificationQuestion(
    id="q-portion",
    question_th="ทานหมดไหม?",
    options=[
        ClarificationOption(label="หมด"),
        ClarificationOption(label="ครึ่งจาน", multiplier=0.5),
    ],
)


def _jpeg_with_gps(size=(3000, 2000), orientation: int | None = None) -> bytes:
    img = Image.new("RGB", size, "orange")
    exif = Image.Exif()
    exif[0x010F] = "PrivatePhoneMaker"
    if orientation:
        exif[0x0112] = orientation
    exif.get_ifd(0x8825)[2] = (13.0, 45.0, 0.0)
    out = BytesIO()
    img.save(out, "JPEG", exif=exif, comment=b"private-comment")
    return out.getvalue()


# --- Photos ---------------------------------------------------------------------------


async def test_upload_strips_metadata_and_downscales(api_client: AsyncClient, s3):
    hdr = await _athlete(api_client)
    original = _jpeg_with_gps(orientation=6)
    assert b"PrivatePhoneMaker" in original and b"private-comment" in original

    res = await api_client.post(
        f"{LOGS_URL}/upload-photo", headers=hdr, files={"file": ("a.jpg", original, "image/jpeg")}
    )
    assert res.status_code == 201, res.text
    stored = s3.objects[res.json()["object_key"]]
    assert b"PrivatePhoneMaker" not in stored and b"private-comment" not in stored
    img = Image.open(BytesIO(stored))
    assert len(img.getexif()) == 0
    assert img.format == "JPEG"
    assert max(img.size) == 1600
    assert img.height > img.width  # orientation 6 is a portrait photo


@pytest.mark.parametrize("fmt,mode", [("PNG", "RGBA"), ("WEBP", "RGB"), ("PNG", "P")])
async def test_upload_accepts_other_formats(api_client: AsyncClient, s3, fmt, mode):
    hdr = await _athlete(api_client)
    out = BytesIO()
    Image.new(mode, (40, 30)).save(out, fmt)
    res = await api_client.post(
        f"{LOGS_URL}/upload-photo",
        headers=hdr,
        files={"file": ("a", out.getvalue(), f"image/{fmt.lower()}")},
    )
    assert res.status_code == 201, res.text
    assert res.json()["object_key"].endswith(".jpg")


async def test_upload_rejects_non_images_and_reports_storage_outage(
    api_client: AsyncClient, s3
):
    hdr = await _athlete(api_client)
    fake = await api_client.post(
        f"{LOGS_URL}/upload-photo",
        headers=hdr,
        files={"file": ("a.jpg", b"<script>alert(1)</script>", "image/jpeg")},
    )
    assert fake.status_code == 400, fake.text

    s3.fail = True
    down = await api_client.post(
        f"{LOGS_URL}/upload-photo",
        headers=hdr,
        files={"file": ("a.jpg", _jpeg_with_gps((50, 50)), "image/jpeg")},
    )
    assert down.status_code == 503, down.text
    assert s3.objects == {}


def test_image_pixel_limit(monkeypatch):
    monkeypatch.setattr(storage, "MAX_OTHER_PIXELS", 100)
    out = BytesIO()
    Image.new("RGB", (11, 10)).save(out, "PNG")
    with pytest.raises(storage.HTTPException) as exc:
        storage.sanitize_image(out.getvalue())
    assert exc.value.status_code == 400


async def test_photo_link_is_signed_on_every_read(
    api_client: AsyncClient, owner_session, created_logs, monkeypatch
):
    hdr = await _athlete(api_client)
    key = f"{ORG_A_ID}/athletes/{ATH_001_ID}/meals/{uuid.uuid4().hex}.jpg"
    log = await _create(api_client, hdr, photo_keys=[key])
    created_logs.append(log["id"])
    row = await owner_session.get(FoodLog, uuid.UUID(log["id"]))
    assert row.photo_urls == [key]  # the database holds a key, not an expiring link

    monkeypatch.setattr(storage, "PHOTO_URL_TTL_SECONDS", 1234)
    again = await api_client.get(f"/api/v1/food-logs/{log['id']}", headers=hdr)
    url = urlsplit(again.json()["photo_urls"][0])
    assert url.path == f"/{settings.minio_bucket}/{key}"
    assert parse_qs(url.query)["X-Amz-Expires"] == ["1234"]


async def test_foreign_photo_references_are_rejected(api_client: AsyncClient):
    hdr = await _athlete(api_client)
    name = f"{uuid.uuid4().hex}.jpg"
    for key in (
        f"{ORG_A_ID}/athletes/{ATH_002_ID}/meals/{name}",
        f"{uuid.uuid4()}/athletes/{ATH_001_ID}/meals/{name}",
        f"{ORG_A_ID}/athletes/{ATH_001_ID}/meals/../../{ATH_002_ID}/meals/{name}",
        "http://169.254.169.254/latest/meta-data",
    ):
        res = await api_client.post(
            LOGS_URL, headers=hdr, json={"meal_slot": "LUNCH", "photo_keys": [key]}
        )
        assert res.status_code == 422, f"{key}: {res.text}"


@pytest.mark.parametrize(
    "field,value",
    [
        ("ai_raw_output", {"matched_items": [{"kcal": 1}]}),
        ("ai_confidence_score", 0.99),
        ("photo_urls", ["https://evil.example/a.jpg"]),
    ],
)
async def test_client_cannot_set_server_owned_fields(api_client: AsyncClient, field, value):
    hdr = await _athlete(api_client)
    res = await api_client.post(LOGS_URL, headers=hdr, json={"meal_slot": "LUNCH", field: value})
    assert res.status_code == 422, res.text


def test_legacy_urls_are_resigned_only_when_ours():
    key = f"{ORG_A_ID}/athletes/{ATH_001_ID}/meals/{uuid.uuid4().hex}.png"
    base = f"http://{settings.minio_endpoint}/{settings.minio_bucket}"
    other = key.replace(str(ATH_001_ID), str(ATH_002_ID))
    urls = storage.sign_meal_photos(
        [f"{base}/{key}?X-Amz-Expires=3600&X-Amz-Signature=old", f"{base}/{other}",
         f"https://evil.example/{settings.minio_bucket}/{key}", 5],
        organization_id=ORG_A_ID,
        athlete_id=ATH_001_ID,
    )
    assert len(urls) == 1
    assert urlsplit(urls[0]).path.endswith(key) and "Signature=old" not in urls[0]


# --- Food matching --------------------------------------------------------------------


@pytest.mark.parametrize(
    "label,expected",
    [
        ("ข้าวสวย", "ข้าวสวยหอมมะลิ"),
        ("ข้าวผัด กะเพราอกไก่", "ข้าวผัดกะเพราอกไก่"),
        ("ไข่ต้ม", "ไข่ต้มสุก"),
        ("ต้มยำกุ้งนํ้าใส", "ต้มยำกุ้งน้ำใส"),
        ("salmon", None),
        *[
            (dish, None)
            for dish in (
                "ข้าวขาหมู", "หมูกระทะ", "ผัดไทย", "ผัดไทยกุ้งสด", "ข้าว", "ไข่ดาว", "ไข่",
                "แกงส้ม", "ชานมไข่มุก", "พิซซ่า", "ข้าวผัดหมู", "ผัดกะเพราหมูสับ", "ไก่ทอด",
                "ส้มตำปูปลาร้า", "น้ำเปล่า", "ก๋วยเตี๋ยวเรือ",
            )
        ],
    ],
)
async def test_only_the_same_food_is_matched(owner_session, label, expected):
    from app.modules.ai_intelligence.food_matching import find_exact_food

    food = await find_exact_food(owner_session, label)
    assert (food.name_th if food else None) == expected


async def test_unknown_food_is_reported_not_dropped(
    api_client: AsyncClient, created_logs, monkeypatch
):
    _stub_vlm(monkeypatch, "ข้าวสวย", "ชานมไข่มุก", "ข้าวขาหมู")
    hdr = await _athlete(api_client)
    log = await _create(api_client, hdr)
    created_logs.append(log["id"])
    res = await api_client.post(f"/api/v1/ai/food-logs/{log['id']}/analyze", headers=hdr)
    assert res.status_code == 200, res.text
    body = res.json()
    assert Decimal(body["total_kcal"]) == Decimal("130.00")  # rice only, no guesses
    assert body["totals_incomplete"] is True
    assert body["workflow_status"] == "NEEDS_CLARIFICATION"
    tea, pork = body["ai_raw_output"]["unmatched_items"]
    assert (tea["label_th"], tea["suggestions"]) == ("ชานมไข่มุก", [])
    assert "ข้าวหมูแดง" in [s["name_th"] for s in pork["suggestions"]]

    item = {"food_item_id": str(RICE_ID), "portion_g": 100}
    done = await api_client.patch(
        f"/api/v1/food-logs/{log['id']}/confirm",
        headers=hdr,
        json={"athlete_confirmed_items": [item, item, item]},
    )
    assert done.status_code == 200, done.text
    assert done.json()["totals_incomplete"] is False


# --- Clarification --------------------------------------------------------------------


async def _analyzed(api_client, hdr, monkeypatch, created_logs) -> str:
    _stub_vlm(monkeypatch, "ข้าวสวย", questions=(OIL, PORTION))
    log = await _create(api_client, hdr)
    created_logs.append(log["id"])
    res = await api_client.post(f"/api/v1/ai/food-logs/{log['id']}/analyze", headers=hdr)
    assert res.status_code == 200, res.text
    return log["id"]


BOTH = [
    {"question_id": "q-oil", "option_index": 1},
    {"question_id": "q-portion", "option_index": 1},
]


@pytest.mark.parametrize("via", ["clarify", "confirm"])
@pytest.mark.parametrize("answers", [BOTH, BOTH[::-1]])
async def test_oil_and_portion_answers_combine_and_count_once(
    api_client: AsyncClient, owner_session, created_logs, monkeypatch, via, answers
):
    events: list[str] = []
    original = ws_manager.publish_event

    async def spy(session, org_id, event_type, payload, **kw):
        events.append(event_type)
        return await original(session, org_id, event_type, payload, **kw)

    monkeypatch.setattr(ws_manager, "publish_event", spy)
    hdr = await _athlete(api_client)
    log_id = await _analyzed(api_client, hdr, monkeypatch, created_logs)
    if via == "clarify":
        res = await api_client.post(
            f"/api/v1/ai/food-logs/{log_id}/clarify", headers=hdr, json={"answers": answers}
        )
    else:
        res = await api_client.patch(
            f"/api/v1/food-logs/{log_id}/confirm",
            headers=hdr,
            json={
                "athlete_confirmed_items": [{"food_item_id": str(RICE_ID), "portion_g": 100}],
                "clarification_answers": answers,
            },
        )
    assert res.status_code == 200, res.text
    body = res.json()
    # Rice 100 g: 130 kcal, 0.3 g fat -> half is 65 kcal, 0.15 g -> +10 g oil (90 kcal)
    assert Decimal(body["total_kcal"]) == Decimal("155.00")
    assert Decimal(body["total_fat_g"]) == Decimal("10.15")
    assert body["workflow_status"] == "DIETITIAN_REVIEW"
    assert {a["answer"] for a in body["clarification_qa"]["answers"]} == {"มันมาก", "ครึ่งจาน"}
    assert events.count("food_log.review_ready") == 1
    rows = (
        await owner_session.execute(
            select(StreakEvent).where(
                StreakEvent.ref_entity_id == uuid.UUID(log_id),
                StreakEvent.event_type == "MEAL_LOGGED",
            )
        )
    ).scalars().all()
    assert len(rows) == 1


async def test_bad_clarification_answers_are_422(
    api_client: AsyncClient, created_logs, monkeypatch
):
    hdr = await _athlete(api_client)
    log_id = await _analyzed(api_client, hdr, monkeypatch, created_logs)
    for payload in (
        {"answers": {"portion_consumed": 50}},
        {"portion_consumed": 0.5},
        {"answers": [{"question_id": "q-portion", "option_index": 3}]},
        {"answers": [{"question_id": "q-portion", "option_index": -1}]},
        {"answers": [{"question_id": "nope", "option_index": 0}]},
        {"answers": [BOTH[0], BOTH[0]]},
        {"answers": [{**BOTH[0], "fat_delta_g": 40}]},
    ):
        res = await api_client.post(
            f"/api/v1/ai/food-logs/{log_id}/clarify", headers=hdr, json=payload
        )
        assert res.status_code == 422, f"{payload}: {res.text}"
    still = await api_client.get(f"/api/v1/food-logs/{log_id}", headers=hdr)
    assert still.json()["workflow_status"] == "NEEDS_CLARIFICATION"


async def test_adherence_only_athlete_never_sees_fat_numbers(
    api_client: AsyncClient, owner_session, created_logs, monkeypatch
):
    hdr = await _athlete(api_client)
    set_mode = update(AthleteProfile).where(AthleteProfile.id == ATH_001_ID)
    await owner_session.execute(set_mode.values(nutrition_display_mode="ADHERENCE_ONLY"))
    await owner_session.commit()
    try:
        log_id = await _analyzed(api_client, hdr, monkeypatch, created_logs)
        before = await api_client.get(f"/api/v1/food-logs/{log_id}", headers=hdr)
        after = await api_client.post(
            f"/api/v1/ai/food-logs/{log_id}/clarify", headers=hdr, json={"answers": BOTH}
        )
        assert after.status_code == 200, after.text
        for res in (before, after):
            assert res.json()["ai_raw_output"]["clarification_questions"]
            assert "fat_delta_g" not in res.text
            assert "protein_g" not in res.text
    finally:
        await owner_session.execute(set_mode.values(nutrition_display_mode="FULL_MACROS"))
        await owner_session.commit()
