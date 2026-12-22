from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class DashboardKpis(BaseModel):
    total_assigned_athletes: int
    active_logging_rate_pct: int
    pending_review_queue: int
    at_risk_alerts: int


class ComplianceTrendPoint(BaseModel):
    day_label: str
    cho_pct: int
    pro_pct: int


class AttentionQueueItem(BaseModel):
    id: str
    athlete_id: UUID
    athlete_code: str
    display_name: str
    severity: str  # RED | AMBER | INFO
    category: str
    message: str


class AthleteMonitoringRow(BaseModel):
    athlete_id: UUID
    athlete_code: str
    display_name: str
    team_name: str | None = None
    day_type: str
    food_log_progress: str
    hydration_status: str
    care_status: str
    latest_weight_kg: Decimal | None = None
    nutrition_display_mode: str
    gamification_enabled: bool
    current_streak_days: int | None = None
    flame_state: str | None = None
    as_of_date: date


class DietitianOverviewResponse(BaseModel):
    kpis: DashboardKpis
    compliance_trend: list[ComplianceTrendPoint]
    attention_queue: list[AttentionQueueItem]
    athlete_monitoring: list[AthleteMonitoringRow]
