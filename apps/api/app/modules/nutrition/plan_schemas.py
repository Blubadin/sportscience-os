from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DayType = Literal[
    "REST",
    "LIGHT",
    "MODERATE",
    "HEAVY",
    "COMPETITION",
    "CARB_LOAD",
    "TRAVEL",
]
MealSlot = Literal[
    "BREAKFAST",
    "MORNING_SNACK",
    "LUNCH",
    "PRE_TRAINING",
    "INTRA_TRAINING",
    "POST_TRAINING",
    "DINNER",
    "PRE_SLEEP",
]
PlanStatus = Literal["DRAFT", "ACTIVE", "ARCHIVED"]


class PlanItemPayload(BaseModel):
    food_item_id: UUID | None = None
    name_th: str | None = None
    portion_g: float = Field(..., gt=0, le=5000)
    unit_label: str | None = None
    unit_name: str | None = None
    servings_count: float | None = None
    kcal: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    sodium_mg: float | None = None
    alternative: str | None = None


class PlanMealPayload(BaseModel):
    meal_slot: MealSlot
    scheduled_time: time | None = None
    sort_order: int = 0
    dietitian_notes: str | None = None
    items: list[PlanItemPayload] = Field(default_factory=list)


class NutritionPlanCreateRequest(BaseModel):
    athlete_id: UUID | None = None
    is_template: bool = False
    template_name: str | None = None
    title: str = Field(..., min_length=1, max_length=200)
    season_phase: str = Field(default="IN_SEASON", min_length=1, max_length=64)
    day_type: DayType = "MODERATE"
    status: PlanStatus = "ACTIVE"
    reference_weight_kg: Decimal | None = None
    target_kcal: Decimal | None = None
    target_cho_g_per_kg: Decimal | None = None
    target_pro_g_per_kg: Decimal | None = None
    target_fat_g_per_kg: Decimal | None = None
    target_fluid_ml: int | None = None
    adjustment_reason: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    meals: list[PlanMealPayload] = Field(default_factory=list)


class NutritionPlanUpdateRequest(BaseModel):
    title: str | None = None
    season_phase: str | None = None
    day_type: DayType | None = None
    reference_weight_kg: Decimal | None = None
    target_kcal: Decimal | None = None
    target_cho_g_per_kg: Decimal | None = None
    target_pro_g_per_kg: Decimal | None = None
    target_fat_g_per_kg: Decimal | None = None
    target_fluid_ml: int | None = None
    adjustment_reason: str = Field(..., min_length=1, max_length=1000)
    effective_from: date | None = None
    effective_to: date | None = None
    meals: list[PlanMealPayload] | None = None


class NutritionPlanCopyRequest(BaseModel):
    target_athlete_id: UUID
    auto_scale_by_weight: bool = True
    title: str | None = None
    adjustment_reason: str | None = None


class PlanMealResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    meal_slot: str
    scheduled_time: time | None = None
    sort_order: int
    dietitian_notes: str | None = None
    items: list[dict] = Field(default_factory=list)


class NutritionPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    athlete_id: UUID | None = None
    is_template: bool
    template_name: str | None = None
    title: str
    season_phase: str
    day_type: str
    status: str
    version_number: int
    parent_plan_id: UUID | None = None
    reference_weight_kg: Decimal
    target_kcal: Decimal | None = None
    target_cho_g_per_kg: Decimal | None = None
    target_pro_g_per_kg: Decimal | None = None
    target_fat_g_per_kg: Decimal | None = None
    target_fluid_ml: int
    adjustment_reason: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    created_by: UUID
    created_at: datetime
    meals: list[PlanMealResponse] = Field(default_factory=list)
    protein_pacing: list[dict] = Field(default_factory=list)
    display_mode_applied: str | None = None
