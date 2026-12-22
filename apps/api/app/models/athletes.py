import uuid
from datetime import date, datetime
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
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AthleteProfile(Base):
    __tablename__ = "athlete_profiles"
    __table_args__ = (
        CheckConstraint("biological_sex IN ('MALE', 'FEMALE')", name="ck_athletes_sex"),
        CheckConstraint(
            "care_status IN ('ACTIVE', 'ATTENTION', 'INJURED', 'INACTIVE')",
            name="ck_athletes_care_status",
        ),
        CheckConstraint(
            "nutrition_display_mode IN ('FULL_MACROS', 'PORTION_BLOCKS', 'ADHERENCE_ONLY')",
            name="ck_athletes_display_mode",
        ),
        UniqueConstraint("organization_id", "athlete_code", name="uq_athletes_org_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=True
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    athlete_code: Mapped[str] = mapped_column(Text, nullable=False)
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teams.id"), nullable=True
    )
    position: Mapped[str | None] = mapped_column(Text, nullable=True)
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    biological_sex: Mapped[str] = mapped_column(Text, nullable=False)
    care_status: Mapped[str] = mapped_column(Text, nullable=False, server_default="ACTIVE")
    nutrition_display_mode: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="FULL_MACROS"
    )
    gamification_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    streak_min_logs_per_day: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="2"
    )
    dietary_restrictions: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    allergies: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    primary_dietitian_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AthleteCareAssignment(Base):
    __tablename__ = "athlete_care_assignments"
    __table_args__ = (
        UniqueConstraint("athlete_id", "staff_user_id", name="uq_care_assignment_athlete_staff"),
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
    staff_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    assignment_role: Mapped[str] = mapped_column(Text, nullable=False)
    can_view_detailed_food_logs: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    can_view_nutrition_summary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AthleteAnthropometry(Base):
    __tablename__ = "athlete_anthropometry"
    __table_args__ = (
        CheckConstraint(
            "method IN ('INBODY', 'TANITA', 'DXA', 'SKINFOLD', 'SCALE')",
            name="ck_anthropometry_method",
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
    measured_at: Mapped[date] = mapped_column(Date, nullable=False)
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    body_fat_pct: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    ffm_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    muscle_mass_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    method: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
