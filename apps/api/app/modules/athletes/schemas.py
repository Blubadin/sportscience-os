from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

BiologicalSex = Literal["MALE", "FEMALE"]
CareStatus = Literal["ACTIVE", "ATTENTION", "INJURED", "INACTIVE"]
DisplayMode = Literal["FULL_MACROS", "PORTION_BLOCKS", "ADHERENCE_ONLY"]
AnthroMethod = Literal["INBODY", "TANITA", "DXA", "SKINFOLD", "SCALE"]


class AnthropometryCreateRequest(BaseModel):
    measured_at: date
    height_cm: Decimal | None = Field(default=None, gt=0, le=260)
    weight_kg: Decimal = Field(..., gt=20, le=250)
    body_fat_pct: Decimal | None = Field(default=None, ge=1, le=70)
    ffm_kg: Decimal | None = Field(default=None, gt=10, le=200)
    muscle_mass_kg: Decimal | None = Field(default=None, gt=5, le=150)
    method: AnthroMethod = "INBODY"


class AnthropometryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    athlete_id: UUID
    measured_at: date
    height_cm: Decimal | None = None
    weight_kg: Decimal
    body_fat_pct: Decimal | None = None
    ffm_kg: Decimal | None = None
    muscle_mass_kg: Decimal | None = None
    method: str | None = None
    created_at: datetime


class AthleteCreateRequest(BaseModel):
    athlete_code: str = Field(..., min_length=3, max_length=64)
    team_id: UUID | None = None
    position: str | None = None
    date_of_birth: date
    biological_sex: BiologicalSex
    care_status: CareStatus = "ACTIVE"
    nutrition_display_mode: DisplayMode = "FULL_MACROS"
    gamification_enabled: bool = True
    dietary_restrictions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    initial_anthropometry: AnthropometryCreateRequest | None = None


class DisplayModeUpdateRequest(BaseModel):
    nutrition_display_mode: DisplayMode
    reason: str | None = None


class AthleteListItem(BaseModel):
    id: UUID
    athlete_code: str
    display_name: str
    team_id: UUID | None = None
    team_name: str | None = None
    sport_type: str | None = None
    position: str | None = None
    care_status: str
    nutrition_display_mode: str
    gamification_enabled: bool
    latest_weight_kg: Decimal | None = None
    latest_measured_at: date | None = None
    primary_dietitian_name: str | None = None
    current_streak_days: int | None = None
    flame_state: str | None = None


class AthleteProfileResponse(BaseModel):
    id: UUID
    athlete_code: str
    display_name: str
    team_id: UUID | None = None
    team_name: str | None = None
    sport_type: str | None = None
    position: str | None = None
    date_of_birth: date
    biological_sex: str
    care_status: str
    nutrition_display_mode: str
    gamification_enabled: bool
    streak_min_logs_per_day: int
    dietary_restrictions: list[str]
    allergies: list[str]
    primary_dietitian_id: UUID | None = None
    primary_dietitian_name: str | None = None
    latest_anthropometry: AnthropometryResponse | None = None
    has_active_coach_consent: bool
    allowed_tabs: list[str]
    streak: dict | None = None
    privacy_notice: str | None = None


class NutritionSummaryResponse(BaseModel):
    athlete_id: UUID
    athlete_code: str
    readiness_flag: str
    energy_availability_status: str
    consent_active: bool
    note: str


class DetailedFoodLogItem(BaseModel):
    id: UUID
    log_date: date
    meal_slot: str
    workflow_status: str
    is_clinically_verified: bool
    total_kcal: Decimal | None = None
    total_pro_g: Decimal | None = None
    total_cho_g: Decimal | None = None
    total_fat_g: Decimal | None = None


class StaffUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str
    role: str


class CareTeamMemberResponse(BaseModel):
    staff_user_id: UUID
    full_name: str
    email: str
    role: str
    is_active: bool
    is_primary_dietitian: bool
    can_view_nutrition_summary: bool


class CareAssignmentRequest(BaseModel):
    is_primary_dietitian: bool = False
    can_view_nutrition_summary: bool = True
