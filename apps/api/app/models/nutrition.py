import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    Time,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FoodItem(Base):
    __tablename__ = "food_items"
    __table_args__ = (
        CheckConstraint(
            "source IN ('THAI_FCT', 'INMUCAL', 'USDA', 'ORG_CUSTOM', 'SUPPLEMENT')",
            name="ck_food_items_source",
        ),
        CheckConstraint(
            "state IN ('RAW', 'COOKED', 'READY_TO_EAT', 'LIQUID')",
            name="ck_food_items_state",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=True
    )
    name_th: Mapped[str] = mapped_column(Text, nullable=False)
    name_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default="COOKED")
    raw_to_cooked_factor: Mapped[Decimal | None] = mapped_column(
        Numeric(4, 2), server_default="1.00"
    )
    energy_kcal: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    protein_g: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    carbs_g: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    fat_g: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    fiber_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), server_default="0")
    sodium_mg: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), server_default="0")
    iron_mg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    calcium_mg: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    vitamin_d_iu: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    leucine_g: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    household_servings: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    supplement_meta: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class NutritionPlan(Base):
    __tablename__ = "nutrition_plans"
    __table_args__ = (
        CheckConstraint(
            "day_type IN ('REST', 'LIGHT', 'MODERATE', 'HEAVY', 'COMPETITION', 'CARB_LOAD', 'TRAVEL')",
            name="ck_nutrition_plans_day_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_nutrition_plans_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    athlete_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athlete_profiles.id"), nullable=True
    )
    is_template: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    template_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    season_phase: Mapped[str] = mapped_column(Text, nullable=False)
    day_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="DRAFT")
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    parent_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrition_plans.id"), nullable=True
    )
    reference_weight_kg: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    target_kcal: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    target_cho_g_per_kg: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    target_pro_g_per_kg: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    target_fat_g_per_kg: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    target_fluid_ml: Mapped[int] = mapped_column(Integer, nullable=False)
    adjustment_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class NutritionPlanMeal(Base):
    __tablename__ = "nutrition_plan_meals"
    __table_args__ = (
        CheckConstraint(
            "meal_slot IN ('BREAKFAST', 'MORNING_SNACK', 'LUNCH', 'PRE_TRAINING', 'INTRA_TRAINING', 'POST_TRAINING', 'DINNER', 'PRE_SLEEP')",
            name="ck_plan_meals_slot",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrition_plans.id", ondelete="CASCADE"), nullable=False
    )
    meal_slot: Mapped[str] = mapped_column(Text, nullable=False)
    scheduled_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    dietitian_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    items: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")


class FoodLog(Base):
    __tablename__ = "food_logs"
    __table_args__ = (
        CheckConstraint(
            "input_method IN ('PHOTO', 'TEXT', 'VOICE', 'DB_SEARCH')",
            name="ck_food_logs_input_method",
        ),
        CheckConstraint(
            "workflow_status IN ('DRAFT', 'SUBMITTED', 'AI_PROCESSED', 'NEEDS_CLARIFICATION', 'DIETITIAN_REVIEW', 'FEEDBACK_SENT', 'ATHLETE_ACKNOWLEDGED')",
            name="ck_food_logs_workflow_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athlete_profiles.id", ondelete="CASCADE"), nullable=False
    )
    log_date: Mapped[date] = mapped_column(Date, nullable=False)
    logged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    meal_slot: Mapped[str] = mapped_column(Text, nullable=False)
    input_method: Mapped[str] = mapped_column(Text, nullable=False)
    photo_urls: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    raw_athlete_input: Mapped[str | None] = mapped_column(Text, nullable=True)
    workflow_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="SUBMITTED"
    )
    # 3-Layer Immutable Snapshots
    ai_raw_output: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    ai_confidence_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    clarification_qa: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    athlete_confirmed_items: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    verified_items: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    is_clinically_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    total_kcal: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), server_default="0")
    total_pro_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), server_default="0")
    total_cho_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), server_default="0")
    total_fat_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), server_default="0")
    total_sodium_mg: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), server_default="0")
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HydrationLog(Base):
    __tablename__ = "hydration_logs"
    __table_args__ = (
        CheckConstraint(
            "urine_color_score BETWEEN 1 AND 8",
            name="ck_hydration_urine_color",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("athlete_profiles.id", ondelete="CASCADE"), nullable=False
    )
    log_date: Mapped[date] = mapped_column(Date, nullable=False)
    fluid_ml: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    sodium_mg: Mapped[int | None] = mapped_column(Integer, server_default="0")
    urine_color_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pre_session_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    post_session_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    session_duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    calculated_sweat_rate_l_hr: Mapped[Decimal | None] = mapped_column(
        Numeric(4, 2), nullable=True
    )
    dehydration_pct: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
