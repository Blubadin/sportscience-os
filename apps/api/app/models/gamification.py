import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AthleteStreak(Base):
    __tablename__ = "athlete_streaks"
    __table_args__ = (
        CheckConstraint(
            "flame_state IN ('UNLIT', 'IGNITED', 'BLAZING', 'AT_RISK', 'FROZEN', 'EXTINGUISHED')",
            name="ck_athlete_streaks_flame_state",
        ),
    )

    athlete_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("athlete_profiles.id", ondelete="CASCADE"),
        primary_key=True,
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    current_streak_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    longest_streak_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    flame_points: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    freeze_shields_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    flame_state: Mapped[str] = mapped_column(Text, nullable=False, server_default="UNLIT")
    today_qualified_actions: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_qualified_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_activity_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    paused_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StreakEvent(Base):
    __tablename__ = "streak_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('MEAL_LOGGED', 'TIMING_BONUS', 'HYDRATION_CHECKIN', 'RECOVERY_CHECKIN', 'FEEDBACK_ACKNOWLEDGED', 'SHIELD_EARNED', 'SHIELD_CONSUMED', 'DIETITIAN_PAUSED', 'DIETITIAN_NUDGE', 'STREAK_RESET')",
            name="ck_streak_events_type",
        ),
        Index(
            "uq_streak_events_idempotent",
            "athlete_id",
            "event_type",
            "ref_entity_id",
            unique=True,
            postgresql_where=text("ref_entity_id IS NOT NULL"),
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
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    streak_days_after: Mapped[int] = mapped_column(Integer, nullable=False)
    ref_entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
