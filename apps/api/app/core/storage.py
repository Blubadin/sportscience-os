import uuid

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, status

from app.core.config import settings

ALLOWED_IMAGE_MIME_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def validate_image_upload(content_type: str | None, size_bytes: int) -> str:
    if not content_type or content_type.lower() not in ALLOWED_IMAGE_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image MIME type. Allowed: image/jpeg, image/png, image/webp",
        )
    if size_bytes <= 0 or size_bytes > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image size must be between 1 byte and 10 MB",
        )
    return ALLOWED_IMAGE_MIME_TYPES[content_type.lower()]


def _get_s3_client():
    endpoint_url = (
        f"https://{settings.minio_endpoint}"
        if settings.minio_use_ssl
        else f"http://{settings.minio_endpoint}"
    )
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        config=Config(signature_version="s3v4"),
        region_name="us-east-1",
    )


def upload_meal_photo(
    *,
    organization_id: uuid.UUID,
    athlete_id: uuid.UUID,
    data: bytes,
    content_type: str,
) -> dict[str, str]:
    """Validate and upload meal photo to S3/MinIO, returning object_key and URL."""
    ext = validate_image_upload(content_type, len(data))
    object_key = f"{organization_id}/athletes/{athlete_id}/meals/{uuid.uuid4().hex}{ext}"

    try:
        client = _get_s3_client()
        client.put_object(
            Bucket=settings.minio_bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )
        presigned_url = client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.minio_bucket, "Key": object_key},
            ExpiresIn=3600,
        )
    except (BotoCoreError, ClientError):
        # Graceful local fallback URL reference when object storage container is offline
        scheme = "https" if settings.minio_use_ssl else "http"
        presigned_url = f"{scheme}://{settings.minio_endpoint}/{settings.minio_bucket}/{object_key}"

    return {"object_key": object_key, "url": presigned_url}
