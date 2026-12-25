"""Deterministic handling of the athlete's quick-tap clarification answers.

The client only says which option was tapped. The numeric effect of that option is read
from the stored AI output, so a request can never supply its own multiplier or fat delta.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from fastapi import HTTPException, status

from app.modules.nutrition.schemas import ClarificationAnswer

MIN_PORTION_MULTIPLIER, MAX_PORTION_MULTIPLIER = 0.1, 2.0
MIN_FAT_DELTA_G, MAX_FAT_DELTA_G = -25.0, 40.0


def _r2(val: float) -> float:
    return float(Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def _invalid(detail: str) -> HTTPException:
    return HTTPException(status_code=422, detail=detail)


def resolve_clarification_answers(
    ai_raw_output: dict[str, Any] | None, answers: list[ClarificationAnswer]
) -> dict[str, Any]:
    """Turn tapped options into the record stored in `food_logs.clarification_qa`."""
    questions = {
        q["id"]: q for q in (ai_raw_output or {}).get("clarification_questions") or []
    }
    multiplier = 1.0
    fat_delta = 0.0
    resolved: list[dict[str, Any]] = []
    seen: set[str] = set()
    for answer in answers:
        question = questions.get(answer.question_id)
        if question is None:
            raise _invalid(f"Unknown clarification question '{answer.question_id}'")
        if answer.question_id in seen:
            raise _invalid(f"Question '{answer.question_id}' was answered more than once")
        seen.add(answer.question_id)
        if answer.option_index >= len(question["options"]):
            raise _invalid(f"Unknown option for question '{answer.question_id}'")
        option = question["options"][answer.option_index]
        # Neutral options carry 1.0 and 0.0, so questions combine without overriding.
        multiplier *= float(option.get("multiplier", 1.0))
        fat_delta += float(option.get("fat_delta_g", 0.0))
        resolved.append(
            {
                "question_id": answer.question_id,
                "question_th": question.get("question_th"),
                "answer": option.get("label"),
            }
        )
    return {
        "answers": resolved,
        "portion_consumed": _clamp(
            multiplier, MIN_PORTION_MULTIPLIER, MAX_PORTION_MULTIPLIER
        ),
        "oil_usage_fat_delta_g": _clamp(fat_delta, MIN_FAT_DELTA_G, MAX_FAT_DELTA_G),
    }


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
