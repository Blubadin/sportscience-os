from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.rbac import CurrentUser, verify_athlete_access
from app.core.storage import is_meal_photo_key, sign_meal_photos
from app.models import AthleteProfile, FoodItem, FoodLog, HydrationLog, Message, Notification, User
from app.modules.communication.ws_manager import ws_manager
from app.modules.gamification.engine import record_activity
from app.modules.nutrition.clarification import (
    apply_clarification_answers,
    resolve_clarification_answers,
)
from app.modules.nutrition.schemas import (
    CustomFoodCreateRequest,
    FoodItemResponse,
    FoodLogConfirmRequest,
    FoodLogCreateRequest,
    FoodLogItemInput,
    FoodLogPreviewResponse,
    FoodLogResponse,
    FoodLogVerifyRequest,
    HydrationLogCreateRequest,
    HydrationLogResponse,
)
from app.modules.nutrition.state_machine import assert_transition_allowed


TOTAL_FIELDS = ("total_kcal", "total_pro_g", "total_cho_g", "total_fat_g", "total_sodium_mg")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def search_foods(
    session: AsyncSession,
    *,
    q: str,
    source: str | None = None,
    limit: int = 20,
) -> list[FoodItem]:
    query = select(FoodItem)
    if source:
        query = query.where(FoodItem.source == source)

    term = q.strip()
    if term:
        pattern = f"%{term}%"
        sim_th = func.similarity(FoodItem.name_th, term)
        sim_en = func.coalesce(func.similarity(FoodItem.name_en, term), 0.0)
        best_sim = func.greatest(sim_th, sim_en)
        query = query.where(
            or_(
                FoodItem.name_th.ilike(pattern),
                FoodItem.name_en.ilike(pattern),
                sim_th > 0.15,
                sim_en > 0.15,
            )
        ).order_by(desc(best_sim), FoodItem.name_th)
    else:
        query = query.order_by(FoodItem.category, FoodItem.name_th)

    res = await session.execute(query.limit(max(1, min(limit, 50))))
    return list(res.scalars().all())


async def food_responses_for_viewer(
    session: AsyncSession, current_user: CurrentUser, foods: list[FoodItem]
) -> list[FoodItemResponse]:
    """Search results must not reveal numbers the athlete's display mode hides."""
    mode = "FULL_MACROS"
    if current_user.role == "ATHLETE":
        mode = (
            await session.execute(
                select(AthleteProfile.nutrition_display_mode).where(
                    AthleteProfile.user_id == current_user.id
                )
            )
        ).scalar_one_or_none() or "ADHERENCE_ONLY"
    hidden: dict[str, None] = {}
    if mode != "FULL_MACROS":
        hidden["energy_kcal"] = None
    if mode == "ADHERENCE_ONLY":
        hidden |= dict.fromkeys(
            ("protein_g", "carbs_g", "fat_g", "fiber_g", "sodium_mg", "leucine_g",
             "supplement_meta")
        )
    return [FoodItemResponse.model_validate(f).model_copy(update=hidden) for f in foods]


async def create_custom_food(
    session: AsyncSession,
    current_user: CurrentUser,
    payload: CustomFoodCreateRequest,
) -> FoodItem:
    item = FoodItem(
        organization_id=current_user.organization_id,
        name_th=payload.name_th.strip(),
        name_en=payload.name_en.strip() if payload.name_en else None,
        source="ORG_CUSTOM",
        category=payload.category,
        state=payload.state,
        raw_to_cooked_factor=payload.raw_to_cooked_factor,
        energy_kcal=payload.energy_kcal,
        protein_g=payload.protein_g,
        carbs_g=payload.carbs_g,
        fat_g=payload.fat_g,
        fiber_g=payload.fiber_g,
        sodium_mg=payload.sodium_mg,
        household_servings=[s.model_dump() for s in payload.household_servings],
        is_verified=True,
    )
    session.add(item)
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="CREATE_CUSTOM_FOOD",
        entity_type="FOOD_ITEM",
        entity_id=item.id,
        after_state={"name_th": item.name_th, "source": item.source},
    )
    return item


async def compute_deterministic_totals(
    session: AsyncSession,
    items: list[FoodLogItemInput],
) -> tuple[list[dict[str, Any]], dict[str, Decimal]]:
    """Lookup every food_item_id from DB and compute exact deterministic macros."""
    if not items:
        return [], {
            "total_kcal": Decimal("0.00"),
            "total_pro_g": Decimal("0.00"),
            "total_cho_g": Decimal("0.00"),
            "total_fat_g": Decimal("0.00"),
            "total_sodium_mg": Decimal("0.00"),
        }

    ids = list({i.food_item_id for i in items})
    res = await session.execute(select(FoodItem).where(FoodItem.id.in_(ids)))
    food_map = {f.id: f for f in res.scalars().all()}

    missing = [str(fid) for fid in ids if fid not in food_map]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Food item(s) not found: {', '.join(missing)}",
        )

    snapshot: list[dict[str, Any]] = []
    totals = {
        "total_kcal": Decimal("0"),
        "total_pro_g": Decimal("0"),
        "total_cho_g": Decimal("0"),
        "total_fat_g": Decimal("0"),
        "total_sodium_mg": Decimal("0"),
    }

    for entry in items:
        food = food_map[entry.food_item_id]
        factor = Decimal(str(entry.portion_g)) / Decimal("100")
        kcal = _q2(Decimal(food.energy_kcal) * factor)
        pro = _q2(Decimal(food.protein_g) * factor)
        cho = _q2(Decimal(food.carbs_g) * factor)
        fat = _q2(Decimal(food.fat_g) * factor)
        sodium = _q2(Decimal(food.sodium_mg or 0) * factor)
        # Only a dietitian's VerifiedItemInput carries this; athletes cannot set it.
        oil = _q2(Decimal(str(getattr(entry, "fat_adjustment_g", 0))))
        if oil:
            oil = max(oil, -fat)
            fat += oil
            kcal = max(Decimal("0.00"), kcal + oil * 9)

        totals["total_kcal"] += kcal
        totals["total_pro_g"] += pro
        totals["total_cho_g"] += cho
        totals["total_fat_g"] += fat
        totals["total_sodium_mg"] += sodium

        snapshot.append(
            {
                "food_item_id": str(food.id),
                "name_th": food.name_th,
                "name_en": food.name_en,
                "source": food.source,
                "portion_g": float(entry.portion_g),
                "unit_label": entry.unit_label,
                "servings_count": entry.servings_count,
                "household_servings": food.household_servings,
                "kcal": float(kcal),
                "protein_g": float(pro),
                "carbs_g": float(cho),
                "fat_g": float(fat),
                "sodium_mg": float(sodium),
                **({"fat_adjustment_g": float(oil)} if oil else {}),
            }
        )

    totals = {k: _q2(v) for k, v in totals.items()}
    return snapshot, totals


def _mask_items(items: list | None, mode: str) -> list | None:
    if items is None:
        return None
    if mode == "FULL_MACROS":
        return items
    masked: list[dict[str, Any]] = []
    for raw in items:
        entry = dict(raw)
        if mode == "PORTION_BLOCKS":
            entry.pop("kcal", None)
        elif mode == "ADHERENCE_ONLY":
            for k in (
                "kcal", "protein_g", "carbs_g", "fat_g", "sodium_mg", "fat_adjustment_g"
            ):
                entry.pop(k, None)
        masked.append(entry)
    return masked


def _mask_ai_raw_output(
    ai_raw_output: dict[str, Any] | None, mode: str
) -> dict[str, Any] | None:
    if not isinstance(ai_raw_output, dict) or mode == "FULL_MACROS":
        return ai_raw_output
    masked_output = dict(ai_raw_output)
    matched = masked_output.get("matched_items")
    if isinstance(matched, list):
        masked_output["matched_items"] = _mask_items(matched, mode)
    questions = masked_output.get("clarification_questions")
    if mode == "ADHERENCE_ONLY" and isinstance(questions, list):
        masked_output["clarification_questions"] = [
            {
                **q,
                "options": [
                    {k: v for k, v in opt.items() if k != "fat_delta_g"}
                    for opt in q.get("options", [])
                ],
            }
            for q in questions
        ]
    return masked_output


def _mask_clarification_qa(qa: dict[str, Any] | None, mode: str) -> dict[str, Any] | None:
    if not isinstance(qa, dict) or mode != "ADHERENCE_ONLY":
        return qa
    return {k: v for k, v in qa.items() if k != "oil_usage_fat_delta_g"}


def _totals_incomplete(log: FoodLog) -> bool:
    """AI saw foods missing from the database and the athlete has not replaced them all."""
    if log.is_clinically_verified or not isinstance(log.ai_raw_output, dict):
        return False
    unresolved = (log.clarification_qa or {}).get("unresolved_foods")
    if unresolved is not None:
        return bool(unresolved)
    unmatched = log.ai_raw_output.get("unmatched_items") or []
    matched = log.ai_raw_output.get("matched_items") or []
    current = log.athlete_confirmed_items or []
    return bool(unmatched) and len(current) < len(matched) + len(unmatched)


def _visible_totals(values: dict[str, Any], *, viewer_role: str, mode: str) -> dict[str, Any]:
    if viewer_role != "ATHLETE" or mode == "FULL_MACROS":
        return values
    if mode == "ADHERENCE_ONLY":
        return dict.fromkeys(values)
    return {**values, "total_kcal": None}


def format_food_log_response(
    log: FoodLog,
    *,
    viewer_role: str,
    athlete: AthleteProfile | None = None,
    athlete_display_name: str | None = None,
) -> FoodLogResponse:
    mode = athlete.nutrition_display_mode if athlete else "FULL_MACROS"
    apply_blind = viewer_role == "ATHLETE" and mode != "FULL_MACROS"

    resp = FoodLogResponse(
        id=log.id,
        organization_id=log.organization_id,
        athlete_id=log.athlete_id,
        athlete_code=athlete.athlete_code if athlete else None,
        athlete_display_name=athlete_display_name,
        log_date=log.log_date,
        logged_at=log.logged_at,
        meal_slot=log.meal_slot,
        input_method=log.input_method,
        photo_urls=sign_meal_photos(
            log.photo_urls, organization_id=log.organization_id, athlete_id=log.athlete_id
        ),
        raw_athlete_input=log.raw_athlete_input,
        workflow_status=log.workflow_status,
        ai_raw_output=(
            _mask_ai_raw_output(log.ai_raw_output, mode)
            if apply_blind
            else log.ai_raw_output
        ),
        ai_confidence_score=log.ai_confidence_score,
        clarification_qa=(
            _mask_clarification_qa(log.clarification_qa, mode)
            if apply_blind
            else log.clarification_qa
        ),
        athlete_confirmed_items=(
            _mask_items(log.athlete_confirmed_items, mode)
            if apply_blind
            else log.athlete_confirmed_items
        ),
        verified_items=(
            _mask_items(log.verified_items, mode) if apply_blind else log.verified_items
        ),
        is_clinically_verified=log.is_clinically_verified,
        totals_incomplete=_totals_incomplete(log),
        **_visible_totals(
            {name: getattr(log, name) for name in TOTAL_FIELDS},
            viewer_role=viewer_role,
            mode=mode,
        ),
        reviewed_by=log.reviewed_by,
        reviewed_at=log.reviewed_at,
        acknowledged_at=log.acknowledged_at,
        display_mode_applied=mode if viewer_role == "ATHLETE" else "FULL_MACROS",
    )
    return resp


async def create_food_log(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    payload: FoodLogCreateRequest,
) -> FoodLogResponse:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "detailed_food_logs"
    )
    if any(
        not is_meal_photo_key(
            key, organization_id=athlete.organization_id, athlete_id=athlete.id
        )
        for key in payload.photo_keys
    ):
        raise HTTPException(
            status_code=422,
            detail="photo_keys must come from this athlete's upload-photo response",
        )
    snapshot, totals = await compute_deterministic_totals(session, payload.items)

    log = FoodLog(
        organization_id=athlete.organization_id,
        athlete_id=athlete.id,
        log_date=payload.log_date or date.today(),
        logged_at=datetime.now(timezone.utc),
        meal_slot=payload.meal_slot.upper(),
        input_method=payload.input_method,
        photo_urls=payload.photo_keys,
        raw_athlete_input=payload.raw_athlete_input,
        workflow_status="SUBMITTED",
        athlete_confirmed_items=snapshot if snapshot else None,
        is_clinically_verified=False,  # Guardrail: never verified on submission
        **totals,
    )
    session.add(log)
    await session.flush()

    resp = format_food_log_response(
        log, viewer_role=current_user.role, athlete=athlete
    )
    await ws_manager.publish_event(
        session,
        athlete.organization_id,
        "food_log.status_changed",
        {"food_log_id": str(log.id), "athlete_id": str(athlete.id), "status": log.workflow_status},
    )
    return resp


async def list_athlete_food_logs(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    log_date: date | None = None,
) -> list[FoodLogResponse]:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "detailed_food_logs"
    )
    query = select(FoodLog).where(FoodLog.athlete_id == athlete.id)
    if log_date is not None:
        query = query.where(FoodLog.log_date == log_date)
    query = query.order_by(desc(FoodLog.logged_at)).limit(100)
    logs = list((await session.execute(query)).scalars().all())
    return [
        format_food_log_response(log, viewer_role=current_user.role, athlete=athlete)
        for log in logs
    ]


async def get_food_log(
    session: AsyncSession,
    current_user: CurrentUser,
    log_id: UUID,
) -> FoodLogResponse:
    log = await session.get(FoodLog, log_id)
    if log is None or log.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log not found")
    athlete = await verify_athlete_access(
        session, current_user, log.athlete_id, "detailed_food_logs"
    )
    return format_food_log_response(log, viewer_role=current_user.role, athlete=athlete)


async def submit_for_review(
    session: AsyncSession, athlete: AthleteProfile, log: FoodLog
) -> None:
    """Hand a log to the dietitian: shared by manual confirm and AI clarification."""
    assert_transition_allowed(log.workflow_status, "DIETITIAN_REVIEW")
    log.workflow_status = "DIETITIAN_REVIEW"
    await session.flush()

    await record_activity(
        session,
        athlete.id,
        "MEAL_LOGGED",
        ref_entity_id=log.id,
        meal_slot=log.meal_slot,
    )

    await ws_manager.publish_event(
        session,
        athlete.organization_id,
        "food_log.review_ready",
        {"food_log_id": str(log.id), "athlete_id": str(athlete.id), "status": log.workflow_status},
    )


async def _resolve_confirmation(
    session: AsyncSession, log: FoodLog, payload: FoodLogConfirmRequest
) -> tuple[list[dict[str, Any]] | None, dict[str, Any], dict[str, Any] | None]:
    """Items, totals and Q&A record that confirming `payload` stores. Changes nothing."""
    items = log.athlete_confirmed_items
    totals = {name: getattr(log, name) for name in TOTAL_FIELDS}
    qa = log.clarification_qa
    if payload.athlete_confirmed_items is not None:
        items, totals = await compute_deterministic_totals(
            session, payload.athlete_confirmed_items
        )
    if payload.clarification_answers:
        qa = resolve_clarification_answers(log.ai_raw_output, payload.clarification_answers)
        items, totals = apply_clarification_answers(items or [], qa)
    if payload.athlete_note and payload.athlete_note.strip():
        qa = {**(qa or {}), "note": payload.athlete_note.strip()}
    if payload.unresolved_foods is not None:
        known = {
            u["label_th"] for u in (log.ai_raw_output or {}).get("unmatched_items") or []
        }
        if not known.issuperset(payload.unresolved_foods):
            raise HTTPException(
                status_code=422, detail="unresolved_foods must be labels from the AI result"
            )
        qa = {**(qa or {}), "unresolved_foods": payload.unresolved_foods}
    return items, totals, qa


async def preview_food_log(
    session: AsyncSession,
    current_user: CurrentUser,
    log_id: UUID,
    payload: FoodLogConfirmRequest,
) -> FoodLogPreviewResponse:
    """Totals for the confirm screen, from the same code that confirming uses."""
    log = await session.get(FoodLog, log_id)
    if log is None or log.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log not found")
    athlete = await verify_athlete_access(
        session, current_user, log.athlete_id, "detailed_food_logs"
    )
    assert_transition_allowed(log.workflow_status, "DIETITIAN_REVIEW")
    _items, totals, _qa = await _resolve_confirmation(session, log, payload)
    return FoodLogPreviewResponse(
        **_visible_totals(
            totals, viewer_role=current_user.role, mode=athlete.nutrition_display_mode
        )
    )


async def confirm_food_log(
    session: AsyncSession,
    current_user: CurrentUser,
    log_id: UUID,
    payload: FoodLogConfirmRequest,
) -> FoodLogResponse:
    log = (
        await session.execute(
            select(FoodLog).where(FoodLog.id == log_id).with_for_update()
        )
    ).scalar_one_or_none()
    if log is None or log.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log not found")
    athlete = await verify_athlete_access(
        session, current_user, log.athlete_id, "detailed_food_logs"
    )

    assert_transition_allowed(log.workflow_status, "DIETITIAN_REVIEW")

    # Never overwrite ai_raw_output!
    items, totals, qa = await _resolve_confirmation(session, log, payload)
    log.athlete_confirmed_items = items
    log.clarification_qa = qa
    for k, v in totals.items():
        setattr(log, k, v)

    await submit_for_review(session, athlete, log)
    return format_food_log_response(log, viewer_role=current_user.role, athlete=athlete)


async def get_review_queue(
    session: AsyncSession,
    current_user: CurrentUser,
) -> list[FoodLogResponse]:
    res = await session.execute(
        select(FoodLog)
        .where(
            FoodLog.organization_id == current_user.organization_id,
            FoodLog.workflow_status == "DIETITIAN_REVIEW",
        )
        .order_by(
            FoodLog.ai_confidence_score.asc().nulls_first(),
            FoodLog.logged_at.asc(),
        )
        .limit(100)
    )
    logs = list(res.scalars().all())
    if not logs:
        return []

    ath_ids = {l.athlete_id for l in logs}
    athletes = {
        a.id: a
        for a in (
            await session.execute(
                select(AthleteProfile).where(AthleteProfile.id.in_(ath_ids))
            )
        )
        .scalars()
        .all()
    }
    user_ids = {a.user_id for a in athletes.values() if a.user_id}
    users = (
        {
            u.id: u
            for u in (
                await session.execute(select(User).where(User.id.in_(user_ids)))
            )
            .scalars()
            .all()
        }
        if user_ids
        else {}
    )

    out: list[FoodLogResponse] = []
    for log in logs:
        ath = athletes.get(log.athlete_id)
        name = (
            users[ath.user_id].full_name
            if ath and ath.user_id and ath.user_id in users
            else f"{ath.athlete_code} ({ath.position or 'Athlete'})"
            if ath
            else None
        )
        out.append(
            format_food_log_response(
                log,
                viewer_role=current_user.role,
                athlete=ath,
                athlete_display_name=name,
            )
        )
    return out


async def verify_food_log(
    session: AsyncSession,
    current_user: CurrentUser,
    log_id: UUID,
    payload: FoodLogVerifyRequest,
) -> FoodLogResponse:
    log = (
        await session.execute(
            select(FoodLog).where(FoodLog.id == log_id).with_for_update()
        )
    ).scalar_one_or_none()
    if log is None or log.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log not found")
    athlete = await verify_athlete_access(
        session, current_user, log.athlete_id, "detailed_food_logs"
    )
    if current_user.role != "SPORTS_DIETITIAN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SPORTS_DIETITIAN may clinically verify food logs",
        )

    assert_transition_allowed(log.workflow_status, "FEEDBACK_SENT")

    # 3-Layer Immutability: write ONLY verified_items, NEVER touch ai_raw_output or athlete_confirmed_items
    snapshot, totals = await compute_deterministic_totals(session, payload.verified_items)
    log.verified_items = snapshot
    for k, v in totals.items():
        setattr(log, k, v)
    log.is_clinically_verified = True
    log.reviewed_by = current_user.id
    log.reviewed_at = datetime.now(timezone.utc)
    log.workflow_status = "FEEDBACK_SENT"

    # Automatically post linked feedback message into athlete chat
    feedback_msg = Message(
        organization_id=athlete.organization_id,
        athlete_id=athlete.id,
        sender_id=current_user.id,
        linked_entity_type="FOOD_LOG",
        linked_entity_id=log.id,
        body=payload.feedback_note.strip(),
    )
    session.add(feedback_msg)
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="VERIFY_FOOD_LOG",
        entity_type="FOOD_LOG",
        entity_id=log.id,
        after_state={
            "workflow_status": log.workflow_status,
            "is_clinically_verified": True,
            "total_kcal": str(log.total_kcal),
        },
        reason=payload.feedback_note.strip(),
    )

    await ws_manager.publish_event(
        session,
        athlete.organization_id,
        "food_log.status_changed",
        {"food_log_id": str(log.id), "athlete_id": str(athlete.id), "status": log.workflow_status},
    )
    await ws_manager.publish_event(
        session,
        athlete.organization_id,
        "message.created",
        {
            "id": str(feedback_msg.id),
            "athlete_id": str(athlete.id),
            "linked_entity_type": "FOOD_LOG",
            "linked_entity_id": str(log.id),
            "body": feedback_msg.body,
        },
    )
    return format_food_log_response(log, viewer_role=current_user.role, athlete=athlete)


async def acknowledge_food_log(
    session: AsyncSession,
    current_user: CurrentUser,
    log_id: UUID,
) -> FoodLogResponse:
    log = await session.get(FoodLog, log_id)
    if log is None or log.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log not found")
    athlete = await verify_athlete_access(
        session, current_user, log.athlete_id, "detailed_food_logs"
    )
    assert_transition_allowed(log.workflow_status, "ATHLETE_ACKNOWLEDGED")

    log.workflow_status = "ATHLETE_ACKNOWLEDGED"
    log.acknowledged_at = datetime.now(timezone.utc)
    await session.flush()

    await record_activity(
        session,
        athlete.id,
        "FEEDBACK_ACKNOWLEDGED",
        ref_entity_id=log.id,
    )

    await ws_manager.publish_event(
        session,
        athlete.organization_id,
        "food_log.status_changed",
        {"food_log_id": str(log.id), "athlete_id": str(athlete.id), "status": log.workflow_status},
    )
    return format_food_log_response(log, viewer_role=current_user.role, athlete=athlete)


def _format_hydration(log: HydrationLog) -> HydrationLogResponse:
    dehyd_pct = float(log.dehydration_pct) if log.dehydration_pct is not None else None
    rehydration_ml: int | None = None
    if log.pre_session_weight_kg is not None and log.post_session_weight_kg is not None:
        loss_kg = float(log.pre_session_weight_kg - log.post_session_weight_kg)
        if loss_kg > 0:
            rehydration_ml = round(loss_kg * 1000 * 1.25)
    return HydrationLogResponse(
        id=log.id,
        organization_id=log.organization_id,
        athlete_id=log.athlete_id,
        log_date=log.log_date,
        fluid_ml=log.fluid_ml,
        sodium_mg=log.sodium_mg,
        urine_color_score=log.urine_color_score,
        pre_session_weight_kg=log.pre_session_weight_kg,
        post_session_weight_kg=log.post_session_weight_kg,
        session_duration_min=log.session_duration_min,
        calculated_sweat_rate_l_hr=log.calculated_sweat_rate_l_hr,
        dehydration_pct=log.dehydration_pct,
        dehydration_alert=bool(dehyd_pct is not None and dehyd_pct > 2.0),
        rehydration_target_ml=rehydration_ml,
        created_at=log.created_at,
    )


async def create_hydration_log(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    payload: HydrationLogCreateRequest,
) -> HydrationLogResponse:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "profile_core"
    )
    dehyd_pct: Decimal | None = None
    sweat_rate: Decimal | None = None

    if payload.pre_session_weight_kg is not None and payload.post_session_weight_kg is not None:
        pre = Decimal(payload.pre_session_weight_kg)
        post = Decimal(payload.post_session_weight_kg)
        loss = pre - post
        dehyd_pct = _q2((loss / pre) * Decimal("100"))
        if payload.session_duration_min and payload.session_duration_min > 0:
            fluid_l = Decimal(payload.fluid_ml) / Decimal("1000")
            duration_hr = Decimal(payload.session_duration_min) / Decimal("60")
            sweat_rate = _q2((loss + fluid_l) / duration_hr)

    log = HydrationLog(
        organization_id=athlete.organization_id,
        athlete_id=athlete.id,
        log_date=payload.log_date or date.today(),
        fluid_ml=payload.fluid_ml,
        sodium_mg=payload.sodium_mg,
        urine_color_score=payload.urine_color_score,
        pre_session_weight_kg=payload.pre_session_weight_kg,
        post_session_weight_kg=payload.post_session_weight_kg,
        session_duration_min=payload.session_duration_min,
        calculated_sweat_rate_l_hr=sweat_rate,
        dehydration_pct=dehyd_pct,
    )
    session.add(log)
    await session.flush()

    if dehyd_pct is not None and dehyd_pct > Decimal("2.0") and athlete.primary_dietitian_id:
        session.add(
            Notification(
                organization_id=athlete.organization_id,
                recipient_user_id=athlete.primary_dietitian_id,
                severity="AMBER",
                category="DEHYDRATION",
                title=f"แจ้งเตือนภาวะขาดน้ำ ({athlete.athlete_code})",
                body=f"ขาดน้ำหลังซ้อม {dehyd_pct}% (เกินเกณฑ์ 2.0%) ควรชดเชยน้ำ 125%–150%",
                linked_entity_type="HYDRATION_LOG",
                linked_entity_id=log.id,
            )
        )
        await session.flush()

    await record_activity(
        session,
        athlete.id,
        "HYDRATION_CHECKIN",
        ref_entity_id=log.id,
    )

    return _format_hydration(log)


async def list_hydration_logs(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
    log_date: date | None = None,
) -> list[HydrationLogResponse]:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "profile_core"
    )
    query = select(HydrationLog).where(HydrationLog.athlete_id == athlete.id)
    if log_date is not None:
        query = query.where(HydrationLog.log_date == log_date)
    query = query.order_by(desc(HydrationLog.created_at)).limit(50)
    logs = list((await session.execute(query)).scalars().all())
    return [_format_hydration(l) for l in logs]
