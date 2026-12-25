from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_log
from app.core.rbac import CurrentUser, verify_athlete_access
from app.models import (
    AthleteAnthropometry,
    AthleteProfile,
    FoodItem,
    NutritionPlan,
    NutritionPlanMeal,
)
from app.modules.communication.ws_manager import ws_manager
from app.modules.nutrition.calc_engine import (
    calculate_protein_pacing,
    get_periodized_macro_targets,
    rescale_meal_plan_items,
)
from app.modules.nutrition.plan_schemas import (
    NutritionPlanCopyRequest,
    NutritionPlanCreateRequest,
    NutritionPlanResponse,
    NutritionPlanUpdateRequest,
    PlanMealPayload,
    PlanMealResponse,
)


async def _latest_weight_kg(
    session: AsyncSession, athlete_id: UUID | None
) -> Decimal | None:
    if athlete_id is None:
        return None
    res = await session.execute(
        select(AthleteAnthropometry.weight_kg)
        .where(AthleteAnthropometry.athlete_id == athlete_id)
        .order_by(desc(AthleteAnthropometry.measured_at))
        .limit(1)
    )
    return res.scalar_one_or_none()


async def _enrich_meal_items(
    session: AsyncSession, items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    food_ids = [
        UUID(str(i["food_item_id"]))
        for i in items
        if i.get("food_item_id") is not None
    ]
    food_map: dict[UUID, FoodItem] = {}
    if food_ids:
        res = await session.execute(select(FoodItem).where(FoodItem.id.in_(food_ids)))
        food_map = {f.id: f for f in res.scalars().all()}

    enriched: list[dict[str, Any]] = []
    for raw in items:
        item = dict(raw)
        if item.get("food_item_id"):
            item["food_item_id"] = str(item["food_item_id"])
            food = food_map.get(UUID(item["food_item_id"]))
            if food is not None:
                factor = float(item.get("portion_g", 0)) / 100.0
                item["name_th"] = food.name_th
                item["kcal"] = round(float(food.energy_kcal) * factor, 2)
                item["protein_g"] = round(float(food.protein_g) * factor, 2)
                item["carbs_g"] = round(float(food.carbs_g) * factor, 2)
                item["fat_g"] = round(float(food.fat_g) * factor, 2)
                item["sodium_mg"] = round(float(food.sodium_mg or 0) * factor, 2)
                if not item.get("unit_name") and food.household_servings:
                    item["unit_name"] = food.household_servings[0].get("unit")
        enriched.append(item)
    return enriched


def _mask_plan_for_athlete(
    resp: NutritionPlanResponse, mode: str
) -> NutritionPlanResponse:
    if mode == "FULL_MACROS":
        return resp
    resp.target_kcal = None
    for meal in resp.meals:
        masked_items = []
        for raw in meal.items:
            it = dict(raw)
            it.pop("kcal", None)
            if mode == "ADHERENCE_ONLY":
                for k in ("protein_g", "carbs_g", "fat_g", "sodium_mg"):
                    it.pop(k, None)
            masked_items.append(it)
        meal.items = masked_items
    if mode == "ADHERENCE_ONLY":
        resp.target_cho_g_per_kg = None
        resp.target_pro_g_per_kg = None
        resp.target_fat_g_per_kg = None
        resp.protein_pacing = []
    resp.display_mode_applied = mode
    return resp


async def build_plan_response(
    session: AsyncSession,
    plan: NutritionPlan,
    *,
    viewer_role: str,
    athlete: AthleteProfile | None = None,
) -> NutritionPlanResponse:
    res = await session.execute(
        select(NutritionPlanMeal)
        .where(NutritionPlanMeal.plan_id == plan.id)
        .order_by(NutritionPlanMeal.sort_order.asc())
    )
    meals = list(res.scalars().all())
    meals_dict = [
        {"meal_slot": m.meal_slot, "items": m.items or []} for m in meals
    ]
    pacing = calculate_protein_pacing(meals_dict, float(plan.reference_weight_kg))

    resp = NutritionPlanResponse(
        id=plan.id,
        organization_id=plan.organization_id,
        athlete_id=plan.athlete_id,
        is_template=plan.is_template,
        template_name=plan.template_name,
        title=plan.title,
        season_phase=plan.season_phase,
        day_type=plan.day_type,
        status=plan.status,
        version_number=plan.version_number,
        parent_plan_id=plan.parent_plan_id,
        reference_weight_kg=plan.reference_weight_kg,
        target_kcal=plan.target_kcal,
        target_cho_g_per_kg=plan.target_cho_g_per_kg,
        target_pro_g_per_kg=plan.target_pro_g_per_kg,
        target_fat_g_per_kg=plan.target_fat_g_per_kg,
        target_fluid_ml=plan.target_fluid_ml,
        adjustment_reason=plan.adjustment_reason,
        effective_from=plan.effective_from,
        effective_to=plan.effective_to,
        created_by=plan.created_by,
        created_at=plan.created_at,
        meals=[PlanMealResponse.model_validate(m) for m in meals],
        protein_pacing=pacing,
        display_mode_applied=(
            athlete.nutrition_display_mode
            if viewer_role == "ATHLETE" and athlete
            else "FULL_MACROS"
        ),
    )

    if viewer_role == "ATHLETE" and athlete and athlete.nutrition_display_mode != "FULL_MACROS":
        return _mask_plan_for_athlete(resp, athlete.nutrition_display_mode)
    return resp


async def create_nutrition_plan(
    session: AsyncSession,
    current_user: CurrentUser,
    payload: NutritionPlanCreateRequest,
) -> NutritionPlanResponse:
    if current_user.role != "SPORTS_DIETITIAN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SPORTS_DIETITIAN may create nutrition plans",
        )

    athlete: AthleteProfile | None = None
    if not payload.is_template:
        if payload.athlete_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="athlete_id is required when is_template is false",
            )
        athlete = await verify_athlete_access(
            session, current_user, payload.athlete_id, "meal_plan"
        )

    ref_weight = payload.reference_weight_kg or await _latest_weight_kg(
        session, payload.athlete_id
    ) or Decimal("70.00")
    preset = get_periodized_macro_targets(float(ref_weight), payload.day_type)

    # Archive any previous ACTIVE plan for this athlete & day_type if publishing ACTIVE
    if athlete and payload.status == "ACTIVE":
        await session.execute(
            update(NutritionPlan)
            .where(
                NutritionPlan.athlete_id == athlete.id,
                NutritionPlan.status == "ACTIVE",
                NutritionPlan.day_type == payload.day_type,
            )
            .values(status="ARCHIVED")
        )

    plan = NutritionPlan(
        organization_id=current_user.organization_id,
        athlete_id=athlete.id if athlete else None,
        is_template=payload.is_template,
        template_name=payload.template_name,
        title=payload.title.strip(),
        season_phase=payload.season_phase,
        day_type=payload.day_type,
        status=payload.status,
        version_number=1,
        parent_plan_id=None,
        reference_weight_kg=ref_weight,
        target_kcal=payload.target_kcal or Decimal(str(preset["target_kcal"])),
        target_cho_g_per_kg=payload.target_cho_g_per_kg or Decimal(str(preset["target_cho_g_per_kg"])),
        target_pro_g_per_kg=payload.target_pro_g_per_kg or Decimal(str(preset["target_pro_g_per_kg"])),
        target_fat_g_per_kg=payload.target_fat_g_per_kg or Decimal(str(preset["target_fat_g_per_kg"])),
        target_fluid_ml=payload.target_fluid_ml or int(preset["target_fluid_ml"]),
        adjustment_reason=payload.adjustment_reason,
        effective_from=payload.effective_from or date.today(),
        effective_to=payload.effective_to,
        created_by=current_user.id,
    )
    session.add(plan)
    await session.flush()

    for idx, meal in enumerate(payload.meals):
        enriched = await _enrich_meal_items(
            session, [i.model_dump() for i in meal.items]
        )
        session.add(
            NutritionPlanMeal(
                organization_id=current_user.organization_id,
                plan_id=plan.id,
                meal_slot=meal.meal_slot,
                scheduled_time=meal.scheduled_time,
                sort_order=meal.sort_order or idx,
                dietitian_notes=meal.dietitian_notes,
                items=enriched,
            )
        )
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="CREATE_NUTRITION_PLAN",
        entity_type="NUTRITION_PLAN",
        entity_id=plan.id,
        after_state={
            "title": plan.title,
            "version_number": 1,
            "day_type": plan.day_type,
            "status": plan.status,
        },
        reason=payload.adjustment_reason,
    )

    if athlete and plan.status == "ACTIVE":
        await ws_manager.publish_event(
            session,
            current_user.organization_id,
            "plan.published",
            {"plan_id": str(plan.id), "athlete_id": str(athlete.id), "version": 1},
        )

    return await build_plan_response(
        session, plan, viewer_role=current_user.role, athlete=athlete
    )


async def update_nutrition_plan_versioned(
    session: AsyncSession,
    current_user: CurrentUser,
    plan_id: UUID,
    payload: NutritionPlanUpdateRequest,
) -> NutritionPlanResponse:
    """Create a NEW immutable version, archive the previous version, and record audit_logs."""
    if current_user.role != "SPORTS_DIETITIAN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SPORTS_DIETITIAN may edit nutrition plans",
        )
    old_plan = await session.get(NutritionPlan, plan_id)
    if old_plan is None or old_plan.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")

    athlete: AthleteProfile | None = None
    if old_plan.athlete_id is not None:
        athlete = await verify_athlete_access(
            session, current_user, old_plan.athlete_id, "meal_plan"
        )

    # Archive previous version (never overwrite historical nutrition plans!)
    old_plan.status = "ARCHIVED"

    new_plan = NutritionPlan(
        organization_id=old_plan.organization_id,
        athlete_id=old_plan.athlete_id,
        is_template=old_plan.is_template,
        template_name=old_plan.template_name,
        title=payload.title or old_plan.title,
        season_phase=payload.season_phase or old_plan.season_phase,
        day_type=payload.day_type or old_plan.day_type,
        status="ACTIVE",
        version_number=old_plan.version_number + 1,
        parent_plan_id=old_plan.id,
        reference_weight_kg=payload.reference_weight_kg or old_plan.reference_weight_kg,
        target_kcal=payload.target_kcal if payload.target_kcal is not None else old_plan.target_kcal,
        target_cho_g_per_kg=(
            payload.target_cho_g_per_kg
            if payload.target_cho_g_per_kg is not None
            else old_plan.target_cho_g_per_kg
        ),
        target_pro_g_per_kg=(
            payload.target_pro_g_per_kg
            if payload.target_pro_g_per_kg is not None
            else old_plan.target_pro_g_per_kg
        ),
        target_fat_g_per_kg=(
            payload.target_fat_g_per_kg
            if payload.target_fat_g_per_kg is not None
            else old_plan.target_fat_g_per_kg
        ),
        target_fluid_ml=(
            payload.target_fluid_ml
            if payload.target_fluid_ml is not None
            else old_plan.target_fluid_ml
        ),
        adjustment_reason=payload.adjustment_reason.strip(),
        effective_from=payload.effective_from or date.today(),
        effective_to=payload.effective_to or old_plan.effective_to,
        created_by=current_user.id,
    )
    session.add(new_plan)
    await session.flush()

    if payload.meals is not None:
        for idx, meal in enumerate(payload.meals):
            enriched = await _enrich_meal_items(
                session, [i.model_dump() for i in meal.items]
            )
            session.add(
                NutritionPlanMeal(
                    organization_id=new_plan.organization_id,
                    plan_id=new_plan.id,
                    meal_slot=meal.meal_slot,
                    scheduled_time=meal.scheduled_time,
                    sort_order=meal.sort_order or idx,
                    dietitian_notes=meal.dietitian_notes,
                    items=enriched,
                )
            )
    else:
        old_meals = (
            await session.execute(
                select(NutritionPlanMeal)
                .where(NutritionPlanMeal.plan_id == old_plan.id)
                .order_by(NutritionPlanMeal.sort_order.asc())
            )
        ).scalars().all()
        for m in old_meals:
            session.add(
                NutritionPlanMeal(
                    organization_id=new_plan.organization_id,
                    plan_id=new_plan.id,
                    meal_slot=m.meal_slot,
                    scheduled_time=m.scheduled_time,
                    sort_order=m.sort_order,
                    dietitian_notes=m.dietitian_notes,
                    items=m.items,
                )
            )
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="UPDATE_PLAN",
        entity_type="NUTRITION_PLAN",
        entity_id=new_plan.id,
        before_state={
            "plan_id": str(old_plan.id),
            "version_number": old_plan.version_number,
            "status": "ACTIVE",
        },
        after_state={
            "plan_id": str(new_plan.id),
            "version_number": new_plan.version_number,
            "parent_plan_id": str(old_plan.id),
            "adjustment_reason": new_plan.adjustment_reason,
        },
        reason=new_plan.adjustment_reason,
    )
    return await build_plan_response(
        session, new_plan, viewer_role=current_user.role, athlete=athlete
    )


async def copy_nutrition_plan(
    session: AsyncSession,
    current_user: CurrentUser,
    source_plan_id: UUID,
    payload: NutritionPlanCopyRequest,
) -> NutritionPlanResponse:
    if current_user.role != "SPORTS_DIETITIAN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SPORTS_DIETITIAN may copy nutrition plans",
        )
    source = await session.get(NutritionPlan, source_plan_id)
    if source is None or source.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source plan not found")

    if source.athlete_id is not None:
        await verify_athlete_access(
            session, current_user, source.athlete_id, "meal_plan"
        )

    target_athlete = await verify_athlete_access(
        session, current_user, payload.target_athlete_id, "meal_plan"
    )
    target_weight = await _latest_weight_kg(session, target_athlete.id) or source.reference_weight_kg
    ratio = (
        float(target_weight) / float(source.reference_weight_kg)
        if payload.auto_scale_by_weight and float(source.reference_weight_kg) > 0
        else 1.0
    )

    source_meals = (
        await session.execute(
            select(NutritionPlanMeal)
            .where(NutritionPlanMeal.plan_id == source.id)
            .order_by(NutritionPlanMeal.sort_order.asc())
        )
    ).scalars().all()

    meals_raw = [
        {
            "meal_slot": m.meal_slot,
            "scheduled_time": m.scheduled_time,
            "sort_order": m.sort_order,
            "dietitian_notes": m.dietitian_notes,
            "items": m.items or [],
        }
        for m in source_meals
    ]
    scaled_meals = (
        rescale_meal_plan_items(
            meals_raw, float(source.reference_weight_kg), float(target_weight)
        )
        if payload.auto_scale_by_weight
        else meals_raw
    )

    await session.execute(
        update(NutritionPlan)
        .where(
            NutritionPlan.athlete_id == target_athlete.id,
            NutritionPlan.status == "ACTIVE",
            NutritionPlan.day_type == source.day_type,
        )
        .values(status="ARCHIVED")
    )

    new_plan = NutritionPlan(
        organization_id=current_user.organization_id,
        athlete_id=target_athlete.id,
        is_template=False,
        title=payload.title or f"{source.title} ({target_athlete.athlete_code})",
        season_phase=source.season_phase,
        day_type=source.day_type,
        status="ACTIVE",
        version_number=1,
        parent_plan_id=source.id,
        reference_weight_kg=target_weight,
        target_kcal=Decimal(str(round(float(source.target_kcal) * ratio, 0))),
        target_cho_g_per_kg=source.target_cho_g_per_kg,
        target_pro_g_per_kg=source.target_pro_g_per_kg,
        target_fat_g_per_kg=source.target_fat_g_per_kg,
        target_fluid_ml=int(round(source.target_fluid_ml * ratio)),
        adjustment_reason=payload.adjustment_reason
        or (
            f"Auto-rescaled from {source.reference_weight_kg}kg to {target_weight}kg (x{ratio:.2f})"
            if payload.auto_scale_by_weight
            else "Copied without auto-rescale"
        ),
        effective_from=date.today(),
        created_by=current_user.id,
    )
    session.add(new_plan)
    await session.flush()

    for m in scaled_meals:
        session.add(
            NutritionPlanMeal(
                organization_id=current_user.organization_id,
                plan_id=new_plan.id,
                meal_slot=m["meal_slot"],
                scheduled_time=m["scheduled_time"],
                sort_order=m["sort_order"],
                dietitian_notes=m["dietitian_notes"],
                items=m["items"],
            )
        )
    await session.flush()

    await record_audit_log(
        session,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="COPY_NUTRITION_PLAN",
        entity_type="NUTRITION_PLAN",
        entity_id=new_plan.id,
        after_state={
            "source_plan_id": str(source.id),
            "target_athlete_id": str(target_athlete.id),
            "auto_scale_by_weight": payload.auto_scale_by_weight,
            "scale_ratio": round(ratio, 3),
        },
        reason=new_plan.adjustment_reason,
    )
    return await build_plan_response(
        session, new_plan, viewer_role=current_user.role, athlete=target_athlete
    )


async def get_active_plan(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
) -> NutritionPlanResponse | None:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "meal_plan"
    )
    res = await session.execute(
        select(NutritionPlan)
        .where(
            NutritionPlan.athlete_id == athlete.id,
            NutritionPlan.status == "ACTIVE",
        )
        .order_by(desc(NutritionPlan.created_at))
        .limit(1)
    )
    plan = res.scalar_one_or_none()
    if plan is None:
        return None
    return await build_plan_response(
        session, plan, viewer_role=current_user.role, athlete=athlete
    )


async def get_plan_history(
    session: AsyncSession,
    current_user: CurrentUser,
    athlete_id: UUID,
) -> list[NutritionPlanResponse]:
    athlete = await verify_athlete_access(
        session, current_user, athlete_id, "meal_plan"
    )
    res = await session.execute(
        select(NutritionPlan)
        .where(NutritionPlan.athlete_id == athlete.id)
        .order_by(desc(NutritionPlan.created_at))
    )
    plans = list(res.scalars().all())
    return [
        await build_plan_response(
            session, p, viewer_role=current_user.role, athlete=athlete
        )
        for p in plans
    ]


async def list_templates(
    session: AsyncSession,
    current_user: CurrentUser,
) -> list[NutritionPlanResponse]:
    if current_user.role != "SPORTS_DIETITIAN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only SPORTS_DIETITIAN may list nutrition plan templates",
        )
    res = await session.execute(
        select(NutritionPlan)
        .where(
            NutritionPlan.organization_id == current_user.organization_id,
            NutritionPlan.is_template.is_(True),
        )
        .order_by(desc(NutritionPlan.created_at))
    )
    plans = list(res.scalars().all())
    return [
        await build_plan_response(session, p, viewer_role=current_user.role)
        for p in plans
    ]
