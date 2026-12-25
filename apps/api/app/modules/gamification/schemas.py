from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

FlameState = Literal[
    "UNLIT",
    "IGNITED",
    "BLAZING",
    "AT_RISK",
    "FROZEN",
    "EXTINGUISHED",
]


class StreakCalendarDay(BaseModel):
    date: date
    label: str
    qualified: bool
    frozen: bool = False


class StreakStatusResponse(BaseModel):
    enabled: bool
    athlete_id: UUID
    current_streak_days: int | None = None
    longest_streak_days: int | None = None
    flame_points: int | None = None
    freeze_shields_count: int | None = None
    flame_state: FlameState | None = None
    today_qualified_actions: int | None = None
    streak_min_logs_per_day: int | None = None
    last_qualified_date: date | None = None
    paused_until: date | None = None
    timezone: str | None = None
    calendar_7d: list[StreakCalendarDay] = Field(default_factory=list)


class StreakSettingsUpdateRequest(BaseModel):
    gamification_enabled: bool | None = None
    streak_min_logs_per_day: int | None = Field(default=None, ge=1, le=6)
    paused_until: date | None = None
    clear_pause: bool = False


class NudgeRequest(BaseModel):
    message: str = Field(
        default="เติมไฟวันนี้กันครับ! บันทึกมื้ออาหารหรือน้ำดื่มอีกนิดเพื่อรักษาสถิติ",
        min_length=1,
        max_length=500,
    )


class NudgeResponse(BaseModel):
    athlete_id: UUID
    sent: bool
    event_date: date
    message: str


class RolloverRequest(BaseModel):
    organization_id: UUID | None = None
    now_utc: datetime | None = None


class RolloverResponse(BaseModel):
    organization_id: UUID
    local_date: date
    evaluated_athletes: int
    at_risk_flagged: int
    shields_consumed: int
    paused_preserved: int
    extinguished: int
