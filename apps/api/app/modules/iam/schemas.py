from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.consent import CURRENT_CONSENT_VERSION

UserRole = Literal[
    "ORG_ADMIN",
    "SPORTS_DIETITIAN",
    "SC_COACH",
    "SPORTS_SCIENCE_STAFF",
    "ATHLETE",
]


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    email: str
    full_name: str
    role: str
    avatar_url: str | None = None
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserSummary


class InviteRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    full_name: str = Field(..., min_length=1, max_length=200)
    role: UserRole
    temporary_password: str = Field(..., min_length=8, max_length=128)


class InviteResponse(BaseModel):
    user: UserSummary
    status: str = "INVITED"


class TeamSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    name: str
    sport_type: str
    season_phase: str | None = None


class ConsentCreateRequest(BaseModel):
    consent_version: str = Field(default=CURRENT_CONSENT_VERSION, min_length=1, max_length=64)
    share_nutrition_summary_with_coach: bool = False
    allow_ai_food_processing: bool = False
    reason: str | None = None


class ConsentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    athlete_id: UUID
    consent_version: str
    share_nutrition_summary_with_coach: bool
    allow_ai_food_processing: bool
    consented_at: datetime
    revoked_at: datetime | None = None
