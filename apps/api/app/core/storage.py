import re
import uuid
from functools import lru_cache
from io import BytesIO
from urllib.parse import unquote, urlsplit

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, status
from PIL import Image, ImageOps

from app.core.config import settings

ALLOWED_IMAGE_MIME_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PHOTO_EDGE_PX = 1600
# JPEG is decoded at reduced scale, so full-resolution phone photos stay cheap.
MAX_JPEG_PIXELS = 64_000_000
MAX_OTHER_PIXELS = 25_000_000
PHOTO_URL_TTL_SECONDS = 3600

_PHOTO_FILE_RE = re.compile(r"[0-9a-f]{32}\.(?:jpg|png|webp)")


def _bad_image(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def validate_image_upload(content_type: str | None, size_bytes: int) -> str:
    if not content_type or content_type.lower() not in ALLOWED_IMAGE_MIME_TYPES:
        raise _bad_image(
            "Unsupported image MIME type. Allowed: image/jpeg, image/png, image/webp"
        )
    if size_bytes <= 0 or size_bytes > MAX_UPLOAD_BYTES:
        raise _bad_image("Image size must be between 1 byte and 10 MB")
    return ALLOWED_IMAGE_MIME_TYPES[content_type.lower()]


def sanitize_image(data: bytes) -> bytes:
    """Decode, orient, downscale and re-encode as JPEG without any source metadata.

    Copying pixels onto a new image drops EXIF (including GPS), XMP and comments.
    """
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as img:
            is_jpeg = img.format in {"JPEG", "MPO"}
            limit = MAX_JPEG_PIXELS if is_jpeg else MAX_OTHER_PIXELS
            if img.width * img.height > limit:
                raise _bad_image("Image resolution is too large")
            if is_jpeg:
                img.draft("RGB", (MAX_PHOTO_EDGE_PX, MAX_PHOTO_EDGE_PX))
            oriented = ImageOps.exif_transpose(img)
            oriented.thumbnail((MAX_PHOTO_EDGE_PX, MAX_PHOTO_EDGE_PX))
            rgba = oriented.convert("RGBA")
    except HTTPException:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise _bad_image("File is not a readable JPEG, PNG or WebP image") from exc

    clean = Image.new("RGB", rgba.size, "white")
    clean.paste(rgba, mask=rgba.getchannel("A"))
    out = BytesIO()
    clean.save(out, format="JPEG", quality=85)
    return out.getvalue()


@lru_cache(maxsize=1)
def _get_s3_client():
    scheme = "https" if settings.minio_use_ssl else "http"
    return boto3.client(
        "s3",
        endpoint_url=f"{scheme}://{settings.minio_endpoint}",
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        config=Config(
            signature_version="s3v4",
            connect_timeout=3,
            read_timeout=15,
            retries={"max_attempts": 2},
        ),
        region_name="us-east-1",
    )


def meal_photo_prefix(organization_id: uuid.UUID, athlete_id: uuid.UUID) -> str:
    return f"{organization_id}/athletes/{athlete_id}/meals/"


def is_meal_photo_key(
    key: str, *, organization_id: uuid.UUID, athlete_id: uuid.UUID
) -> bool:
    """True only for a key this API issued for this exact organization and athlete."""
    prefix = meal_photo_prefix(organization_id, athlete_id)
    return key.startswith(prefix) and bool(_PHOTO_FILE_RE.fullmatch(key[len(prefix) :]))


def _key_from_legacy_url(value: str) -> str | None:
    """Recover the object key from a full URL stored before keys were persisted."""
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    bucket_path = f"/{settings.minio_bucket}/"
    if (
        parts.scheme not in {"http", "https"}
        or parts.netloc != settings.minio_endpoint
        or not parts.path.startswith(bucket_path)
    ):
        return None
    return unquote(parts.path[len(bucket_path) :])


def sign_meal_photos(
    stored: list | None, *, organization_id: uuid.UUID, athlete_id: uuid.UUID
) -> list[str]:
    """Issue fresh short-lived URLs; anything that is not this athlete's photo is dropped."""
    return [
        _sign(key)
        for key in _own_photo_keys(
            stored, organization_id=organization_id, athlete_id=athlete_id
        )
    ]


def _own_photo_keys(
    stored: list | None, *, organization_id: uuid.UUID, athlete_id: uuid.UUID
) -> list[str]:
    keys: list[str] = []
    for value in stored or []:
        if not isinstance(value, str):
            continue
        key = _key_from_legacy_url(value) if "://" in value else value
        if key and is_meal_photo_key(
            key, organization_id=organization_id, athlete_id=athlete_id
        ):
            keys.append(key)
    return keys


def _sign(key: str) -> str:
    return _get_s3_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.minio_bucket, "Key": key},
        ExpiresIn=PHOTO_URL_TTL_SECONDS,
    )


def load_meal_photo(
    stored: list | None, *, organization_id: uuid.UUID, athlete_id: uuid.UUID
) -> bytes | None:
    """Return the first photo as metadata-free JPEG. Blocking: call from a threadpool."""
    if not stored:
        return None
    keys = _own_photo_keys(stored, organization_id=organization_id, athlete_id=athlete_id)
    if not keys:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    try:
        obj = _get_s3_client().get_object(Bucket=settings.minio_bucket, Key=keys[0])
        data = obj["Body"].read()
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in {"NoSuchKey", "404"}:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found"
            ) from exc
        raise _storage_unavailable() from exc
    except BotoCoreError as exc:
        raise _storage_unavailable() from exc
    # Photos stored before sanitizing was introduced may still carry GPS data.
    return sanitize_image(data)


def _storage_unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Photo storage is unavailable. Please try again.",
    )


def upload_meal_photo(
    *,
    organization_id: uuid.UUID,
    athlete_id: uuid.UUID,
    data: bytes,
    content_type: str,
) -> dict[str, str]:
    """Validate, strip metadata and store a meal photo. Blocking: call from a threadpool."""
    validate_image_upload(content_type, len(data))
    clean = sanitize_image(data)
    object_key = f"{meal_photo_prefix(organization_id, athlete_id)}{uuid.uuid4().hex}.jpg"
    try:
        _get_s3_client().put_object(
            Bucket=settings.minio_bucket,
            Key=object_key,
            Body=clean,
            ContentType="image/jpeg",
        )
    except (BotoCoreError, ClientError) as exc:
        raise _storage_unavailable() from exc
    return {"object_key": object_key, "url": _sign(object_key)}
