"""Admin management of who may access an athlete (`athlete_care_assignments`)."""

from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.rbac import CurrentUser, get_care_assignment
from app.models import AthleteCareAssignment, AthleteProfile, User
from app.modules.athletes.schemas import (
    CareAssignmentRequest,
    CareTeamMemberResponse,
    StaffUserResponse,
)

ASSIGNABLE_ROLES = ("SPORTS_DIETITIAN", "SC_COACH", "SPORTS_SCIENCE_STAFF")


async def _get_athlete(
    session: AsyncSession, current_user: CurrentUser, athlete_id: UUID, *, lock: bool = False
) -> AthleteProfile:
    query = select(AthleteProfile).where(
        AthleteProfile.id == athlete_id,
        AthleteProfile.organization_id == current_user.organization_id,
    )
    if lock:
        # Serializes changes to one care team without blocking inserts that reference the athlete
        query = query.with_for_update(key_share=True)
    athlete = (await session.execute(query)).scalar_one_or_none()
    if athlete is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Athlete not found")
    return athlete


def _state(
    athlete: AthleteProfile, staff_user_id: UUID, assignment: AthleteCareAssignment | None
) -> dict[str, Any] | None:
    is_primary = athlete.primary_dietitian_id == staff_user_id
    if assignment is None and not is_primary:
        return None
    return {
        "staff_user_id": str(staff_user_id),
        "is_primary_dietitian": is_primary,
        "can_view_nutrition_summary": (
            assignment.can_view_nutrition_summary if assignment else True
        ),
    }


async def list_assignable_staff(
    session: AsyncSession, current_user: CurrentUser
) -> list[StaffUserResponse]:
    users = await session.execute(
        select(User)
        .where(
            User.organization_id == current_user.organization_id,
            User.role.in_(ASSIGNABLE_ROLES),
            User.is_active.is_(True),
        )
        .order_by(User.role, User.full_name)
    )
    return [StaffUserResponse.model_validate(u) for u in users.scalars().all()]


async def _care_team(
    session: AsyncSession, athlete: AthleteProfile
) -> list[CareTeamMemberResponse]:
    # A primary dietitian has access even without an assignment row, so list them too
    rows = await session.execute(
        select(User, AthleteCareAssignment)
        .outerjoin(
            AthleteCareAssignment,
            (AthleteCareAssignment.staff_user_id == User.id)
            & (AthleteCareAssignment.athlete_id == athlete.id),
        )
        .where(
            User.organization_id == athlete.organization_id,
            or_(
                AthleteCareAssignment.id.is_not(None),
                User.id == athlete.primary_dietitian_id,
            ),
        )
        .order_by(User.role, User.full_name)
    )
    return [
        CareTeamMemberResponse(
            staff_user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            is_primary_dietitian=user.id == athlete.primary_dietitian_id,
            can_view_nutrition_summary=(
                assignment.can_view_nutrition_summary if assignment else True
            ),
        )
        for user, assignment in rows.all()
    ]


async def get_care_team(
    session: AsyncSession, current_user: CurrentUser, athlete_id: UUID
) -> list[CareTeamMemberResponse]:
    return await _care_team(session, await _get_athlete(session, current_user, athlete_id))


async def assign_staff(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    staff_user_id: UUID,
    payload: CareAssignmentRequest,
) -> list[CareTeamMemberResponse]:
    athlete = await _get_athlete(session, current_user, athlete_id, lock=True)
    staff = await session.get(User, staff_user_id)
    if (
        staff is None
        or staff.organization_id != current_user.organization_id
        or not staff.is_active
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff user not found")
    if staff.role not in ASSIGNABLE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Role '{staff.role}' cannot be assigned to an athlete",
        )
    is_dietitian = staff.role == "SPORTS_DIETITIAN"
    if payload.is_primary_dietitian and not is_dietitian:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only a SPORTS_DIETITIAN can be the primary dietitian",
        )
    if is_dietitian and not payload.can_view_nutrition_summary:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Nutrition summary cannot be withheld from an assigned dietitian",
        )

    assignment = await get_care_assignment(session, athlete.id, staff.id)
    before = _state(athlete, staff.id, assignment)

    if payload.is_primary_dietitian and athlete.primary_dietitian_id != staff.id:
        if athlete.primary_dietitian_id is not None:
            previous = await get_care_assignment(
                session, athlete.id, athlete.primary_dietitian_id
            )
            if previous is not None:
                previous.assignment_role = "SPORTS_DIETITIAN"
        athlete.primary_dietitian_id = staff.id
    elif not payload.is_primary_dietitian and athlete.primary_dietitian_id == staff.id:
        athlete.primary_dietitian_id = None

    assignment_role = "PRIMARY_DIETITIAN" if payload.is_primary_dietitian else staff.role
    if assignment is None:
        assignment = AthleteCareAssignment(
            organization_id=athlete.organization_id,
            athlete_id=athlete.id,
            staff_user_id=staff.id,
            assignment_role=assignment_role,
            can_view_detailed_food_logs=is_dietitian,
            can_view_nutrition_summary=payload.can_view_nutrition_summary,
        )
        session.add(assignment)
    else:
        assignment.assignment_role = assignment_role
        assignment.can_view_nutrition_summary = payload.can_view_nutrition_summary
    await session.flush()

    after = _state(athlete, staff.id, assignment)
    if after != before:
        await record_audit_log(
            session,
            organization_id=current_user.organization_id,
            actor_user_id=current_user.id,
            action="ASSIGN_CARE_STAFF" if before is None else "UPDATE_CARE_ASSIGNMENT",
            entity_type="ATHLETE_PROFILE",
            entity_id=athlete.id,
            before_state=before,
            after_state=after,
        )
    return await _care_team(session, athlete)


async def remove_staff(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    staff_user_id: UUID,
) -> list[CareTeamMemberResponse]:
    athlete = await _get_athlete(session, current_user, athlete_id, lock=True)
    assignment = await get_care_assignment(session, athlete.id, staff_user_id)
    before = _state(athlete, staff_user_id, assignment)
    if before is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Care assignment not found"
        )
    if assignment is not None:
        await session.delete(assignment)
    # primary_dietitian_id grants access by itself, so it must go with the assignment
    if athlete.primary_dietitian_id == staff_user_id:
        athlete.primary_dietitian_id = None
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="REMOVE_CARE_STAFF",
        entity_type="ATHLETE_PROFILE",
        entity_id=athlete.id,
        before_state=before,
    )
    return await _care_team(session, athlete)
