from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MessageCreateRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=4000)
    linked_entity_type: str | None = Field(default=None, max_length=64)
    linked_entity_id: UUID | None = None
    attachments: list[dict] = Field(default_factory=list)


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    athlete_id: UUID
    sender_id: UUID
    sender_name: str | None = None
    sender_role: str | None = None
    linked_entity_type: str | None = None
    linked_entity_id: UUID | None = None
    body: str
    attachments: list | None = None
    read_at: datetime | None = None
    created_at: datetime
