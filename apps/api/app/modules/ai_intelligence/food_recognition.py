"""2-Stage Hybrid AI Food Recognition Pipeline.

Stage 1: Visual Decomposition via VLMAdapter (no freehand macro guessing).
Stage 2: Deterministic lookup & math against PostgreSQL `food_items`.

Guardrail: AI outputs MUST NEVER set `is_clinically_verified = true`.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.config import settings
from app.core.consent import AI_CONSENT_VERSIONS, is_adult
from app.core.database import set_tenant_context
from app.core.rbac import CurrentUser, get_active_consent, verify_athlete_access
from app.core.storage import load_meal_photo
from app.models import AthleteProfile, FoodItem, FoodLog
from app.modules.ai_intelligence.food_matching import (
    MAX_SUGGESTIONS,
    find_exact_food,
    suggest_foods,
)
from app.modules.ai_intelligence.usage_limits import (
    refund_quota,
    reserve_quota,
    single_analysis,
)
from app.modules.ai_intelligence.vlm_adapter import (
    VLMAdapter,
    VLMDecompositionResult,
    VLMError,
    get_vlm_adapter,
)
from app.modules.communication.ws_manager import ws_manager
from app.modules.gamification.engine import get_org_timezone
from app.modules.nutrition.clarification import (
    _r2,
    apply_clarification_answers,
    build_clarification_questions,
    resolve_clarification_answers,
)
from app.modules.nutrition.schemas import ClarificationAnswer
from app.modules.nutrition.service import format_food_log_response, submit_for_review
from app.modules.nutrition.state_machine import assert_transition_allowed

logger = logging.getLogger(__name__)

MAX_CATALOG_FOODS = 500
# Below this the model's catalog choice is only a suggestion for the athlete to confirm.
MIN_CATALOG_CONFIDENCE = 0.6
BLOCKED_DETAIL = {
    "AGE": "AI food processing is only available to athletes aged 18 or older",
    "CONSENT": "Active PDPA consent required for AI food processing",
}
VLM_ERROR_STATUS = {"unavailable": 503, "timeout": 504, "invalid_response": 502}
TOTAL_COLUMNS = {
    "total_kcal": "kcal",
    "total_pro_g": "protein_g",
    "total_cho_g": "carbs_g",
    "total_fat_g": "fat_g",
    "total_sodium_mg": "sodium_mg",
}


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


async def _assert_ai_allowed(
    session: AsyncSession, current_user: CurrentUser, log: FoodLog
) -> AthleteProfile:
    """Access, adult-only and consent rules. Checked before sending and again before saving."""
    athlete = await verify_athlete_access(
        session, current_user, log.athlete_id, "detailed_food_logs"
    )
    blocked = await _blocked_reason(session, athlete)
    if blocked is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=BLOCKED_DETAIL[blocked]
        )
    return athlete


async def _blocked_reason(
    session: AsyncSession, athlete: AthleteProfile
) -> Literal["AGE", "CONSENT"] | None:
    if not is_adult(athlete.date_of_birth, await _org_today(session, athlete)):
        return "AGE"
    consent = await get_active_consent(session, athlete.id)
    if (
        consent is None
        or not consent.allow_ai_food_processing
        or consent.consent_version not in AI_CONSENT_VERSIONS
    ):
        return "CONSENT"
    return None


async def get_ai_photo_status(
    session: AsyncSession, current_user: CurrentUser, athlete_id: UUID
) -> Literal["AVAILABLE", "OFF", "AGE", "CONSENT"]:
    """Lets the app offer AI only when an analysis would be accepted."""
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "detailed_food_logs"
    )
    if not settings.ai_photo_enabled:
        return "OFF"
    return await _blocked_reason(session, athlete) or "AVAILABLE"


async def _org_today(session: AsyncSession, athlete: AthleteProfile) -> date:
    _name, org_tz = await get_org_timezone(session, athlete.organization_id)
    return datetime.now(org_tz).date()


async def _load_catalog(session: AsyncSession) -> dict[str, FoodItem]:
    """Foods the model may choose from, under short keys that reveal no database ids."""
    foods = (
        await session.execute(
            select(FoodItem)
            .where(FoodItem.state != "RAW")
            .order_by(FoodItem.organization_id.is_(None), FoodItem.name_th, FoodItem.id)
            .limit(MAX_CATALOG_FOODS)
        )
    ).scalars()
    return {f"F{n}": food for n, food in enumerate(foods, start=1)}


async def _audit(
    session: AsyncSession, current_user: CurrentUser, log: FoodLog, action: str, **state: Any
) -> None:
    await record_audit_log(
        session,
        organization_id=log.organization_id,
        actor_user_id=current_user.id,
        action=action,
        entity_type="FOOD_LOG",
        entity_id=log.id,
        after_state=state,
    )


async def _match_detected_foods(
    session: AsyncSession, stage1: VLMDecompositionResult, catalog: dict[str, FoodItem]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Stage 2: deterministic macros for known foods; everything else needs the athlete."""
    matched: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []
    for det in stage1.detected_items:
        grams = float(det.estimated_grams)
        chosen = catalog.get(det.food_key) if det.food_key else None
        food = await find_exact_food(session, det.label_th)
        if food is None and det.confidence >= MIN_CATALOG_CONFIDENCE:
            food = chosen
        if food is None:
            suggestions = await suggest_foods(session, det.label_th)
            if chosen is not None:
                first = {"food_item_id": str(chosen.id), "name_th": chosen.name_th}
                suggestions = [first, *(s for s in suggestions if s != first)][:MAX_SUGGESTIONS]
            # Never count a guess: the athlete picks a suggestion or searches instead.
            unmatched.append(
                {
                    "label_th": det.label_th,
                    "portion_g": grams,
                    "unit_label": det.household_unit,
                    "confidence": det.confidence,
                    "suggestions": suggestions,
                }
            )
            continue
        factor = grams / 100.0
        matched.append(
            {
                "food_item_id": str(food.id),
                "name_th": food.name_th,
                "source": food.source,
                "cooking_method": det.cooking_method,
                "portion_g": grams,
                "unit_label": det.household_unit,
                "confidence": det.confidence,
                "kcal": _r2(float(food.energy_kcal) * factor),
                "protein_g": _r2(float(food.protein_g) * factor),
                "carbs_g": _r2(float(food.carbs_g) * factor),
                "fat_g": _r2(float(food.fat_g) * factor),
                "sodium_mg": _r2(float(food.sodium_mg or 0) * factor),
            }
        )
    return matched, unmatched


async def _save_analysis(
    session: AsyncSession,
    log: FoodLog,
    stage1: VLMDecompositionResult,
    catalog: dict[str, FoodItem],
) -> None:
    """Write the snapshot to a row-locked log without ever marking it verified."""
    matched, unmatched = await _match_detected_foods(session, stage1, catalog)
    detected = [d.model_dump() for d in stage1.detected_items]
    questions = build_clarification_questions(detected)
    log.ai_raw_output = {
        "stage1_provider": stage1.provider,
        "stage1_model": stage1.model,
        "overall_confidence": stage1.overall_confidence,
        "detected_items": detected,
        "matched_items": matched,
        "unmatched_items": unmatched,
        "clarification_questions": questions,
    }
    log.ai_confidence_score = Decimal(str(_r2(stage1.overall_confidence)))

    if not log.athlete_confirmed_items:
        log.athlete_confirmed_items = matched
        for column, key in TOTAL_COLUMNS.items():
            setattr(log, column, Decimal(str(_r2(sum(item[key] for item in matched)))))

    # Advance strictly through state machine: SUBMITTED -> AI_PROCESSED (-> NEEDS_CLARIFICATION)
    assert_transition_allowed(log.workflow_status, "AI_PROCESSED")
    log.workflow_status = "AI_PROCESSED"
    asks_about_oil = any(q["id"] == "oil_usage" for q in questions)
    if stage1.overall_confidence < 0.80 or asks_about_oil or unmatched:
        assert_transition_allowed(log.workflow_status, "NEEDS_CLARIFICATION")
        log.workflow_status = "NEEDS_CLARIFICATION"
    await session.flush()


async def analyze_food_log(
    session: AsyncSession,
    current_user: CurrentUser,
    log_id: UUID,
    *,
    adapter: VLMAdapter | None = None,
):
    """Run the 2-stage pipeline.

    Uses separate short transactions so no database connection is held while waiting for
    storage or the AI provider. Each one re-applies the transaction-local RLS context.
    """

    async def begin() -> None:
        await set_tenant_context(
            session, current_user.organization_id, current_user.id, current_user.role
        )

    log = await session.get(FoodLog, log_id)
    if log is None or log.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log not found")
    if not settings.ai_photo_enabled:
        await verify_athlete_access(session, current_user, log.athlete_id, "detailed_food_logs")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI analysis is turned off. Please choose foods manually.",
        )
    athlete = await _assert_ai_allowed(session, current_user, log)
    _assert_can_analyze(log)
    if not log.photo_urls and not (log.raw_athlete_input or "").strip():
        raise HTTPException(status_code=422, detail="Add a photo or a note before AI analysis")
    today = await _org_today(session, athlete)
    catalog = await _load_catalog(session)
    await session.commit()

    vlm = adapter or get_vlm_adapter()
    async with single_analysis(log.id):
        photo = await run_in_threadpool(
            load_meal_photo,
            log.photo_urls,
            organization_id=log.organization_id,
            athlete_id=log.athlete_id,
        )
        await reserve_quota(log.organization_id, log.athlete_id, today)

        # Committed before sending, so every disclosure leaves a trace even after a crash.
        await begin()
        await _audit(
            session,
            current_user,
            log,
            "AI_FOOD_ANALYSIS_SENT",
            provider=vlm.provider,
            model=vlm.model,
            photo=photo is not None,
            note=bool((log.raw_athlete_input or "").strip()),
        )
        await session.commit()

        try:
            stage1 = await vlm.decompose_meal(
                meal_slot=log.meal_slot,
                raw_text=log.raw_athlete_input,
                photo_jpeg=photo,
                catalog={key: food.name_th for key, food in catalog.items()},
            )
        except VLMError as exc:
            logger.warning("AI food analysis failed: %s (%s)", exc.reason, exc.detail)
            if exc.reason == "unavailable":
                await refund_quota(log.organization_id, log.athlete_id, today)
            await begin()
            await _audit(
                session, current_user, log, "AI_FOOD_ANALYSIS_FAILED", reason=exc.reason
            )
            await session.commit()
            raise HTTPException(
                status_code=VLM_ERROR_STATUS[exc.reason],
                detail="AI could not analyze this meal. Please choose foods manually.",
            ) from exc

        await begin()
        no_food = not stage1.is_food or not stage1.detected_items
        await _audit(
            session,
            current_user,
            log,
            "AI_FOOD_ANALYSIS_RECEIVED",
            provider=stage1.provider,
            model=stage1.model,
            input_tokens=stage1.input_tokens,
            output_tokens=stage1.output_tokens,
            food_found=not no_food,
        )
        await session.commit()
        if no_food:
            raise HTTPException(
                status_code=422,
                detail="No food was found. Try another photo or choose foods manually.",
            )

        await begin()
        # Re-load with row lock and populate_existing to prevent concurrent verify overwrite
        locked_log = (
            await session.execute(
                select(FoodLog)
                .where(FoodLog.id == log.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if locked_log is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log not found")
        _assert_can_analyze(locked_log)
        # Consent may have been withdrawn while waiting: then nothing is stored.
        athlete = await _assert_ai_allowed(session, current_user, locked_log)
        await _save_analysis(session, locked_log, stage1, catalog)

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
        response = format_food_log_response(
            locked_log, viewer_role=current_user.role, athlete=athlete
        )
        # Commit while the lock is held, so a retry cannot slip in before the row is visible.
        await session.commit()
        return response


async def apply_clarification_to_log(
    session: AsyncSession,
    current_user: CurrentUser,
    log_id: UUID,
    answers: list[ClarificationAnswer],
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
    clarification_qa = resolve_clarification_answers(log.ai_raw_output, answers)
    adjusted_items, totals = apply_clarification_answers(base_items, clarification_qa)
    log.clarification_qa = clarification_qa
    log.athlete_confirmed_items = adjusted_items
    for k, v in totals.items():
        setattr(log, k, v)
    await submit_for_review(session, athlete, log)
    return format_food_log_response(log, viewer_role=current_user.role, athlete=athlete)
