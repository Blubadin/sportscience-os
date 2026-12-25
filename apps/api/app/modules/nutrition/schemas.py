from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

FoodSource = Literal["THAI_FCT", "INMUCAL", "USDA", "ORG_CUSTOM", "SUPPLEMENT"]
FoodState = Literal["RAW", "COOKED", "READY_TO_EAT", "LIQUID"]
InputMethod = Literal["PHOTO", "TEXT", "VOICE", "DB_SEARCH"]


class HouseholdServing(BaseModel):
    unit: str
    grams: float = Field(..., gt=0)


class FoodItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID | None = None
    name_th: str
    name_en: str | None = None
    source: str
    category: str
    state: str
    raw_to_cooked_factor: Decimal | None = None
    # Nutrients are null when the athlete's display mode hides them.
    energy_kcal: Decimal | None = None
    protein_g: Decimal | None = None
    carbs_g: Decimal | None = None
    fat_g: Decimal | None = None
    fiber_g: Decimal | None = None
    sodium_mg: Decimal | None = None
    leucine_g: Decimal | None = None
    household_servings: list[dict] = Field(default_factory=list)
    supplement_meta: dict | None = None
    is_verified: bool


class CustomFoodCreateRequest(BaseModel):
    name_th: str = Field(..., min_length=1, max_length=200)
    name_en: str | None = None
    category: str = "Org Custom"
    state: FoodState = "COOKED"
    raw_to_cooked_factor: Decimal = Decimal("1.00")
    energy_kcal: Decimal = Field(..., ge=0)
    protein_g: Decimal = Field(..., ge=0)
    carbs_g: Decimal = Field(..., ge=0)
    fat_g: Decimal = Field(..., ge=0)
    fiber_g: Decimal = Field(default=Decimal("0"), ge=0)
    sodium_mg: Decimal = Field(default=Decimal("0"), ge=0)
    household_servings: list[HouseholdServing] = Field(default_factory=list)


class FoodLogItemInput(BaseModel):
    food_item_id: UUID
    portion_g: float = Field(..., gt=0, le=5000)
    unit_label: str | None = None
    servings_count: float | None = None


class VerifiedItemInput(FoodLogItemInput):
    fat_adjustment_g: float = Field(
        default=0.0,
        ge=-25.0,
        le=40.0,
        description="Extra or missing cooking oil on top of the database value",
    )


class ClarificationAnswer(BaseModel):
    """Which option the athlete tapped; its numeric effect is read from the AI output."""

    model_config = ConfigDict(extra="forbid")

    question_id: str = Field(..., min_length=1, max_length=100)
    option_index: int = Field(..., ge=0, le=3)


class FoodLogCreateRequest(BaseModel):
    # AI fields and raw photo URLs are server-owned: reject them instead of ignoring them.
    model_config = ConfigDict(extra="forbid")

    log_date: date | None = None
    meal_slot: str = Field(..., min_length=2, max_length=32)
    input_method: InputMethod = "DB_SEARCH"
    raw_athlete_input: str | None = None
    photo_keys: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="`object_key` values returned by the upload-photo endpoint",
    )
    items: list[FoodLogItemInput] = Field(default_factory=list)


class FoodLogConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    athlete_confirmed_items: list[FoodLogItemInput] | None = Field(
        default=None, description="Omit to keep the current items; an empty list clears them"
    )
    clarification_answers: list[ClarificationAnswer] = Field(
        default_factory=list, max_length=2
    )
    athlete_note: str | None = Field(default=None, max_length=500)
    unresolved_foods: list[str] | None = Field(
        default=None,
        max_length=20,
        description="AI labels the athlete ate but could not find in the database",
    )


class FoodLogVerifyRequest(BaseModel):
    verified_items: list[VerifiedItemInput] = Field(..., min_length=1)
    feedback_note: str = Field(
        default="ตรวจสอบรายการอาหารเรียบร้อยแล้วครับ", min_length=1, max_length=2000
    )


class FoodLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    athlete_id: UUID
    athlete_code: str | None = None
    athlete_display_name: str | None = None
    log_date: date
    logged_at: datetime
    meal_slot: str
    input_method: str
    photo_urls: list[str] = Field(default_factory=list)
    raw_athlete_input: str | None = None
    workflow_status: str
    ai_raw_output: dict | None = None
    ai_confidence_score: Decimal | None = None
    clarification_qa: dict | None = None
    athlete_confirmed_items: list | None = None
    verified_items: list | None = None
    is_clinically_verified: bool
    totals_incomplete: bool = Field(
        default=False,
        description="True when AI saw foods that are not in the database and not yet replaced",
    )
    total_kcal: Decimal | None = None
    total_pro_g: Decimal | None = None
    total_cho_g: Decimal | None = None
    total_fat_g: Decimal | None = None
    total_sodium_mg: Decimal | None = None
    reviewed_by: UUID | None = None
    reviewed_at: datetime | None = None
    acknowledged_at: datetime | None = None
    display_mode_applied: str | None = None


class FoodLogPreviewResponse(BaseModel):
    """What confirming would store. Values hidden from the viewer are null."""

    total_kcal: Decimal | None = None
    total_pro_g: Decimal | None = None
    total_cho_g: Decimal | None = None
    total_fat_g: Decimal | None = None
    total_sodium_mg: Decimal | None = None


class HydrationLogCreateRequest(BaseModel):
    log_date: date | None = None
    fluid_ml: int = Field(default=0, ge=0, le=10000)
    sodium_mg: int = Field(default=0, ge=0, le=10000)
    urine_color_score: int | None = Field(default=None, ge=1, le=8)
    pre_session_weight_kg: Decimal | None = Field(default=None, gt=20, le=250)
    post_session_weight_kg: Decimal | None = Field(default=None, gt=20, le=250)
    session_duration_min: int | None = Field(default=None, gt=0, le=600)


class HydrationLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    athlete_id: UUID
    log_date: date
    fluid_ml: int
    sodium_mg: int | None = None
    urine_color_score: int | None = None
    pre_session_weight_kg: Decimal | None = None
    post_session_weight_kg: Decimal | None = None
    session_duration_min: int | None = None
    calculated_sweat_rate_l_hr: Decimal | None = None
    dehydration_pct: Decimal | None = None
    dehydration_alert: bool = False
    rehydration_target_ml: int | None = None
    created_at: datetime
