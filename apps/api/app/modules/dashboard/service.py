from datetime import date, timedelta

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser
from app.models import (
    AthleteAnthropometry,
    AthleteCareAssignment,
    AthleteProfile,
    AthleteStreak,
    FoodLog,
    Team,
    User,
)
from app.modules.dashboard.schemas import (
    AthleteMonitoringRow,
    AttentionQueueItem,
    ComplianceTrendPoint,
    DashboardKpis,
    DietitianOverviewResponse,
)


async def get_dietitian_overview(
    session: AsyncSession,
    current_user: CurrentUser,
) -> DietitianOverviewResponse:
    today = date.today()

    query = select(AthleteProfile).where(
        AthleteProfile.organization_id == current_user.organization_id
    )
    if current_user.role == "SPORTS_DIETITIAN":
        assigned_subq = select(AthleteCareAssignment.athlete_id).where(
            AthleteCareAssignment.staff_user_id == current_user.id
        )
        query = query.where(
            (AthleteProfile.primary_dietitian_id == current_user.id)
            | (AthleteProfile.id.in_(assigned_subq))
        )
    query = query.order_by(AthleteProfile.athlete_code)
    athletes = list((await session.execute(query)).scalars().all())

    teams = {
        t.id: t
        for t in (
            await session.execute(
                select(Team).where(Team.organization_id == current_user.organization_id)
            )
        )
        .scalars()
        .all()
    }
    users = {
        u.id: u
        for u in (
            await session.execute(
                select(User).where(User.organization_id == current_user.organization_id)
            )
        )
        .scalars()
        .all()
    }
    streaks = {
        s.athlete_id: s
        for s in (
            await session.execute(
                select(AthleteStreak).where(
                    AthleteStreak.organization_id == current_user.organization_id
                )
            )
        )
        .scalars()
        .all()
    }

    pending_review_count = int(
        (
            await session.execute(
                select(func.count(FoodLog.id)).where(
                    FoodLog.organization_id == current_user.organization_id,
                    FoodLog.workflow_status == "DIETITIAN_REVIEW",
                )
            )
        ).scalar()
        or 0
    )

    logged_today_res = await session.execute(
        select(FoodLog.athlete_id, func.count(FoodLog.id))
        .where(
            FoodLog.organization_id == current_user.organization_id,
            FoodLog.log_date == today,
        )
        .group_by(FoodLog.athlete_id)
    )
    logged_today_map = {row[0]: int(row[1]) for row in logged_today_res.fetchall()}

    active_logging_athletes = sum(
        1 for ath in athletes if logged_today_map.get(ath.id, 0) > 0
    )
    total_athletes = len(athletes)
    active_rate = (
        round((active_logging_athletes / total_athletes) * 100)
        if total_athletes > 0
        else 0
    )

    attention_queue: list[AttentionQueueItem] = []
    monitoring_rows: list[AthleteMonitoringRow] = []

    for ath in athletes:
        display_name = (
            users[ath.user_id].full_name
            if ath.user_id and ath.user_id in users
            else f"{ath.athlete_code} ({ath.position or 'Athlete'})"
        )
        team = teams.get(ath.team_id) if ath.team_id else None
        streak = streaks.get(ath.id)
        logged_count = logged_today_map.get(ath.id, 0)

        latest_anthro = (
            await session.execute(
                select(AthleteAnthropometry)
                .where(AthleteAnthropometry.athlete_id == ath.id)
                .order_by(desc(AthleteAnthropometry.measured_at))
                .limit(1)
            )
        ).scalar_one_or_none()

        if ath.care_status in {"ATTENTION", "INJURED"}:
            attention_queue.append(
                AttentionQueueItem(
                    id=f"status-{ath.id}",
                    athlete_id=ath.id,
                    athlete_code=ath.athlete_code,
                    display_name=display_name,
                    severity="RED" if ath.care_status == "INJURED" else "AMBER",
                    category="CARE_STATUS",
                    message=(
                        "สถานะบาดเจ็บ — ควรทบทวนแผนโปรตีนและพลังงานฟื้นฟู"
                        if ath.care_status == "INJURED"
                        else "ต้องติดตามใกล้ชิด — ยังไม่มีบันทึกมื้ออาหารวันนี้"
                    ),
                )
            )
        elif ath.gamification_enabled and streak and streak.flame_state == "AT_RISK":
            attention_queue.append(
                AttentionQueueItem(
                    id=f"flame-{ath.id}",
                    athlete_id=ath.id,
                    athlete_code=ath.athlete_code,
                    display_name=display_name,
                    severity="AMBER",
                    category="FUELING_FLAME",
                    message="ไฟใกล้ดับวันนี้ — สามารถส่งแรงเติมไฟให้กำลังใจได้",
                )
            )

        monitoring_rows.append(
            AthleteMonitoringRow(
                athlete_id=ath.id,
                athlete_code=ath.athlete_code,
                display_name=display_name,
                team_name=team.name if team else None,
                day_type="MODERATE",
                food_log_progress=f"{logged_count}/4",
                hydration_status="ปกติ" if logged_count >= 1 else "รอเช็กอิน",
                care_status=ath.care_status,
                latest_weight_kg=latest_anthro.weight_kg if latest_anthro else None,
                nutrition_display_mode=ath.nutrition_display_mode,
                gamification_enabled=ath.gamification_enabled,
                current_streak_days=(
                    streak.current_streak_days
                    if streak and ath.gamification_enabled
                    else None
                ),
                flame_state=(
                    streak.flame_state
                    if streak and ath.gamification_enabled
                    else None
                ),
                as_of_date=today,
            )
        )

    # Sort queue RED before AMBER before INFO
    severity_order = {"RED": 0, "AMBER": 1, "INFO": 2}
    attention_queue.sort(key=lambda item: severity_order.get(item.severity, 3))

    # 7-day compliance series (real log count baseline; Sprint 2/3 will attach macro % targets)
    trend: list[ComplianceTrendPoint] = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        day_count = int(
            (
                await session.execute(
                    select(func.count(func.distinct(FoodLog.athlete_id))).where(
                        FoodLog.organization_id == current_user.organization_id,
                        FoodLog.log_date == day,
                    )
                )
            ).scalar()
            or 0
        )
        pct = round((day_count / total_athletes) * 100) if total_athletes > 0 else 0
        trend.append(
            ComplianceTrendPoint(
                day_label=day.strftime("%d/%m"),
                cho_pct=pct,
                pro_pct=pct,
            )
        )

    at_risk_count = sum(
        1 for a in attention_queue if a.severity in {"RED", "AMBER"}
    )

    return DietitianOverviewResponse(
        kpis=DashboardKpis(
            total_assigned_athletes=total_athletes,
            active_logging_rate_pct=active_rate,
            pending_review_queue=pending_review_count,
            at_risk_alerts=at_risk_count,
        ),
        compliance_trend=trend,
        attention_queue=attention_queue,
        athlete_monitoring=monitoring_rows,
    )
