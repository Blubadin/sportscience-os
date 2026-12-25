"""2-Stage Hybrid AI Food Recognition Pipeline.

Stage 1: Visual Decomposition via VLMAdapter (no freehand macro guessing).
Stage 2: Deterministic lookup & math against PostgreSQL `food_items` (pg_trgm).

Guardrail: AI outputs MUST NEVER set `is_clinically_verified = true`.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurrentUser, get_active_consent, verify_athlete_access
from app.models import FoodItem, FoodLog
from app.modules.ai_intelligence.vlm_adapter import VLMAdapter, get_vlm_adapter
from app.modules.communication.ws_manager import ws_manager
from app.modules.nutrition.service import format_food_log_response
from app.modules.nutrition.state_machine import assert_transition_allowed


def _r2(val: float) -> float:
    return float(Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _assert_can_analyze(log: FoodLog) -> None:
    if log.is_clinically_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Food log has already been clinically verified and cannot be re-analyzed by AI",
        )
    assert_transition_allowed(log.workflow_status, "AI_PROCESSED")
    if log.ai_raw_output is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Food log has already been analyzed by AI",
        )


def _assert_can_clarify(log: FoodLog) -> None:
    if log.is_clinically_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Food log has already been clinically verified and cannot be modified by clarification",
        )
    if log.workflow_status not in {"AI_PROCESSED", "NEEDS_CLARIFICATION"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Clarification is only allowed from 'AI_PROCESSED' or 'NEEDS_CLARIFICATION', "
                f"not '{log.workflow_status}'"
            ),
        )
    assert_transition_allowed(log.workflow_status, "DIETITIAN_REVIEW")


async def _match_food_item(session: AsyncSession, label_th: str) -> FoodItem | None:
    term = label_th.strip()
    if not term:
        return None
    sim = func.similarity(FoodItem.name_th, term)
    res = await session.execute(
        select(FoodItem)
        .where(or_(FoodItem.name_th.ilike(f"%{term}%"), sim > 0.12))
        .order_by(desc(sim))
        .limit(1)
    )
    return res.scalar_one_or_none()


def apply_clarification_answers(
    items: list[dict[str, Any]],
    clarification_qa: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Decimal]]:
    """Deterministically apply athlete quick-tap clarification answers."""
    portion_multiplier = float(clarification_qa.get("portion_consumed", 1.0) or 1.0)
    fat_delta_g = float(clarification_qa.get("oil_usage_fat_delta_g", 0.0) or 0.0)

    adjusted_items: list[dict[str, Any]] = []
    total_kcal = 0.0
    total_pro = 0.0
    total_cho = 0.0
    total_fat = 0.0
    total_sodium = 0.0

    for idx, raw in enumerate(items):
        item = dict(raw)
        grams = _r2(float(item.get("portion_g", 0)) * portion_multiplier)
        kcal = _r2(float(item.get("kcal", 0)) * portion_multiplier)
        pro = _r2(float(item.get("protein_g", 0)) * portion_multiplier)
        cho = _r2(float(item.get("carbs_g", 0)) * portion_multiplier)
        fat = _r2(float(item.get("fat_g", 0)) * portion_multiplier)
        sodium = _r2(float(item.get("sodium_mg", 0)) * portion_multiplier)

        # Apply oil delta to the last/main dish item once (never below 0g fat)
        if fat_delta_g != 0.0 and idx == len(items) - 1:
            new_fat = max(0.0, fat + fat_delta_g)
            applied_delta = new_fat - fat
            fat = _r2(new_fat)
            kcal = _r2(max(0.0, kcal + (applied_delta * 9.0)))

        item["portion_g"] = grams
        item["kcal"] = kcal
        item["protein_g"] = pro
        item["carbs_g"] = cho
        item["fat_g"] = fat
        item["sodium_mg"] = sodium
        adjusted_items.append(item)

        total_kcal += kcal
        total_pro += pro
        total_cho += cho
        total_fat += fat
        total_sodium += sodium

    totals = {
        "total_kcal": Decimal(str(_r2(total_kcal))),
        "total_pro_g": Decimal(str(_r2(total_pro))),
        "total_cho_g": Decimal(str(_r2(total_cho))),
        "total_fat_g": Decimal(str(_r2(total_fat))),
        "total_sodium_mg": Decimal(str(_r2(total_sodium))),
    }
    return adjusted_items, totals


async def run_food_recognition_pipeline(
    session: AsyncSession,
    log: FoodLog,
    *,
    adapter: VLMAdapter | None = None,
) -> dict[str, Any]:
    """Execute 2-Stage Hybrid Pipeline on a FoodLog without verifying it."""
    # Pre-check state without holding a row lock during external VLM call
    _assert_can_analyze(log)

    vlm = adapter or get_vlm_adapter()
    stage1 = await vlm.decompose_meal(
        meal_slot=log.meal_slot,
        raw_text=log.raw_athlete_input,
        photo_url=log.photo_urls[0] if log.photo_urls else None,
    )

    matched_items: list[dict[str, Any]] = []
    total_kcal = 0.0
    total_pro = 0.0
    total_cho = 0.0
    total_fat = 0.0
    total_sodium = 0.0

    for det in stage1.detected_items:
        food = await _match_food_item(session, det.label_th)
        if food is not None:
            factor = float(det.estimated_grams) / 100.0
            kcal = _r2(float(food.energy_kcal) * factor)
            pro = _r2(float(food.protein_g) * factor)
            cho = _r2(float(food.carbs_g) * factor)
            fat = _r2(float(food.fat_g) * factor)
            sodium = _r2(float(food.sodium_mg or 0) * factor)
            matched_items.append(
                {
                    "food_item_id": str(food.id),
                    "name_th": food.name_th,
                    "source": food.source,
                    "cooking_method": det.cooking_method,
                    "portion_g": float(det.estimated_grams),
                    "unit_label": det.household_unit,
                    "confidence": det.confidence,
                    "kcal": kcal,
                    "protein_g": pro,
                    "carbs_g": cho,
                    "fat_g": fat,
                    "sodium_mg": sodium,
                }
            )
            total_kcal += kcal
            total_pro += pro
            total_cho += cho
            total_fat += fat
            total_sodium += sodium

    snapshot = {
        "stage1_provider": stage1.provider,
        "overall_confidence": stage1.overall_confidence,
        "detected_items": [d.model_dump() for d in stage1.detected_items],
        "matched_items": matched_items,
        "clarification_questions": [
            q.model_dump() for q in stage1.clarification_questions
        ],
    }

    # Re-load with row lock and populate_existing to prevent concurrent verify overwrite
    locked_res = await session.execute(
        select(FoodLog)
        .where(FoodLog.id == log.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    locked_log = locked_res.scalar_one_or_none()
    if locked_log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log not found")
    _assert_can_analyze(locked_log)

    locked_log.ai_raw_output = snapshot
    locked_log.ai_confidence_score = Decimal(str(_r2(stage1.overall_confidence)))

    if not locked_log.athlete_confirmed_items:
        locked_log.athlete_confirmed_items = matched_items
        locked_log.total_kcal = Decimal(str(_r2(total_kcal)))
        locked_log.total_pro_g = Decimal(str(_r2(total_pro)))
        locked_log.total_cho_g = Decimal(str(_r2(total_cho)))
        locked_log.total_fat_g = Decimal(str(_r2(total_fat)))
        locked_log.total_sodium_mg = Decimal(str(_r2(total_sodium)))

    # Advance strictly through state machine: SUBMITTED -> AI_PROCESSED (-> NEEDS_CLARIFICATION)
    assert_transition_allowed(locked_log.workflow_status, "AI_PROCESSED")
    needs_clarification = (
        stage1.overall_confidence < 0.80 or len(stage1.clarification_questions) > 0
    )
    if needs_clarification:
        assert_transition_allowed("AI_PROCESSED", "NEEDS_CLARIFICATION")
        locked_log.workflow_status = "NEEDS_CLARIFICATION"
    else:
        locked_log.workflow_status = "AI_PROCESSED"
    await session.flush()

    await ws_manager.publish_event(
        session,
        locked_log.organization_id,
        "food_log.ai_processed",
        {
            "food_log_id": str(locked_log.id),
            "athlete_id": str(locked_log.athlete_id),
            "workflow_status": locked_log.workflow_status,
            "overall_confidence": stage1.overall_confidence,
        },
    )
    return snapshot


async def analyze_food_log(
    session: AsyncSession,
    current_user: CurrentUser,
    log_id: UUID,
    *,
    adapter: VLMAdapter | None = None,
):
    log = await session.get(FoodLog, log_id)
    if log is None or log.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log not found")
    athlete = await verify_athlete_access(
        session, current_user, log.athlete_id, "detailed_food_logs"
    )
    consent = await get_active_consent(session, athlete.id)
    if consent is None or not consent.allow_ai_food_processing:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active PDPA consent required for AI food processing",
        )
    _assert_can_analyze(log)
    await run_food_recognition_pipeline(session, log, adapter=adapter)
    return format_food_log_response(log, viewer_role=current_user.role, athlete=athlete)


async def apply_clarification_to_log(
    session: AsyncSession,
    current_user: CurrentUser,
    log_id: UUID,
    clarification_qa: dict[str, Any],
):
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
    _assert_can_clarify(log)

    base_items = (
        (log.ai_raw_output or {}).get("matched_items")
        or log.athlete_confirmed_items
        or []
    )
    adjusted_items, totals = apply_clarification_answers(base_items, clarification_qa)
    log.clarification_qa = clarification_qa
    log.athlete_confirmed_items = adjusted_items
    for k, v in totals.items():
        setattr(log, k, v)
    log.workflow_status = "DIETITIAN_REVIEW"
    await session.flush()

    return format_food_log_response(log, viewer_role=current_user.role, athlete=athlete)
