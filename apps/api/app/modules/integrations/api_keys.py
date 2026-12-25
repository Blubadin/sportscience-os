import hashlib
import secrets
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.database import AsyncSessionLocal
from app.core.rbac import CurrentUser, get_tenant_db, require_roles
from app.models import IntegrationApiKey

router = APIRouter(prefix="/api/v1/integrations", tags=["Integrations — API Keys"])


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_raw_api_key() -> tuple[str, str, str]:
    raw = f"ss_live_{secrets.token_urlsafe(24)}"
    prefix = raw[:14]
    return raw, prefix, hash_api_key(raw)


async def verify_integration_api_key(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> IntegrationApiKey:
    """Validate X-API-Key header against SHA-256 hashes (pre-tenant lookup)."""
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header",
        )
    digest = hash_api_key(x_api_key.strip())
    async with AsyncSessionLocal() as session:
        res = await session.execute(
            select(IntegrationApiKey).where(
                IntegrationApiKey.key_hash == digest,
                IntegrationApiKey.is_active.is_(True),
            )
        )
        key_row = res.scalar_one_or_none()
        if key_row is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked API key",
            )
        key_row.last_used_at = datetime.now(timezone.utc)
        await session.commit()
        return key_row


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    source_system: str = Field(default="SPORTS_SCOUT_V2", min_length=2, max_length=64)


class ApiKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    source_system: str
    key_prefix: str
    is_active: bool
    last_used_at: datetime | None = None
    created_at: datetime


class ApiKeyCreatedResponse(ApiKeyResponse):
    plaintext_key: str


@router.get("/api-keys", response_model=list[ApiKeyResponse])
async def list_api_keys(
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN", "SPORTS_SCIENCE_STAFF")),
    session: AsyncSession = Depends(get_tenant_db),
) -> list[ApiKeyResponse]:
    res = await session.execute(
        select(IntegrationApiKey)
        .where(IntegrationApiKey.organization_id == current_user.organization_id)
        .order_by(desc(IntegrationApiKey.created_at))
    )
    return [ApiKeyResponse.model_validate(k) for k in res.scalars().all()]


@router.post(
    "/api-keys",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_api_key(
    payload: ApiKeyCreateRequest,
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> ApiKeyCreatedResponse:
    raw, prefix, digest = generate_raw_api_key()
    key_row = IntegrationApiKey(
        organization_id=current_user.organization_id,
        name=payload.name.strip(),
        source_system=payload.source_system.upper(),
        key_prefix=prefix,
        key_hash=digest,
        is_active=True,
        created_by=current_user.id,
    )
    session.add(key_row)
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="CREATE_INTEGRATION_API_KEY",
        entity_type="INTEGRATION_API_KEY",
        entity_id=key_row.id,
        after_state={"name": key_row.name, "source_system": key_row.source_system, "prefix": prefix},
    )
    return ApiKeyCreatedResponse(
        **ApiKeyResponse.model_validate(key_row).model_dump(),
        plaintext_key=raw,
    )


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_id: UUID,
    current_user: CurrentUser = Depends(require_roles("ORG_ADMIN")),
    session: AsyncSession = Depends(get_tenant_db),
) -> None:
    key_row = await session.get(IntegrationApiKey, key_id)
    if key_row is None or key_row.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    key_row.is_active = False
    await session.flush()
    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="REVOKE_INTEGRATION_API_KEY",
        entity_type="INTEGRATION_API_KEY",
        entity_id=key_row.id,
    )
