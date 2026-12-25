"""Pure, deterministic Sports Nutrition Calculation Engine.

Zero database/network side effects so every formula can be unit-tested
against exact clinical reference values.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

DAY_TYPE_PRESETS: dict[str, dict[str, Any]] = {
    "REST": {
        "cho_range": (3.0, 4.0),
        "cho_mid": 3.5,
        "pro_range": (1.6, 2.0),
        "pro_mid": 1.8,
        "fat_range": (1.0, 1.2),
        "fat_mid": 1.1,
        "fluid_ml_per_kg": 35,
        "focus": "ซ่อมแซมกล้ามเนื้อ คุมสัดส่วนร่างกาย เพิ่มผักและไมโครนิวเทรียนต์",
    },
    "LIGHT": {
        "cho_range": (4.0, 5.0),
        "cho_mid": 4.5,
        "pro_range": (1.6, 2.0),
        "pro_mid": 1.8,
        "fat_range": (1.0, 1.0),
        "fat_mid": 1.0,
        "fluid_ml_per_kg": 38,
        "focus": "พลังงานคงที่ ไม่หนักท้อง สำหรับวันฝึกทักษะ/เทคนิค",
    },
    "MODERATE": {
        "cho_range": (5.0, 7.0),
        "cho_mid": 6.0,
        "pro_range": (1.6, 2.2),
        "pro_mid": 1.9,
        "fat_range": (0.8, 1.0),
        "fat_mid": 0.9,
        "fluid_ml_per_kg": 40,
        "focus": "เติมไกลโคเจนให้พอสำหรับซ้อมวันถัดไป (ซ้อม ~1 ชม.)",
    },
    "HEAVY": {
        "cho_range": (7.0, 10.0),
        "cho_mid": 8.5,
        "pro_range": (1.8, 2.2),
        "pro_mid": 2.0,
        "fat_range": (0.8, 1.0),
        "fat_mid": 0.9,
        "fluid_ml_per_kg": 45,
        "focus": "แบ่งมื้อย่อย + Intra-workout CHO + Recovery window เร่งด่วน",
    },
    "COMPETITION": {
        "cho_range": (6.0, 10.0),
        "cho_mid": 8.0,
        "pro_range": (1.6, 1.8),
        "pro_mid": 1.7,
        "fat_range": (0.6, 0.8),
        "fat_mid": 0.7,
        "fluid_ml_per_kg": 45,
        "focus": "เน้นย่อยง่าย ใยอาหารต่ำ (Low residue) ก่อนแข่ง 2–4 ชม.",
    },
    "CARB_LOAD": {
        "cho_range": (8.0, 12.0),
        "cho_mid": 10.0,
        "pro_range": (1.4, 1.6),
        "pro_mid": 1.5,
        "fat_range": (0.5, 0.8),
        "fat_mid": 0.6,
        "fluid_ml_per_kg": 45,
        "focus": "สะสมไกลโคเจนสูงสุด 36–48 ชม. ก่อนแข่งขัน ลดไขมันและกากใย",
    },
    "TRAVEL": {
        "cho_range": (4.0, 5.0),
        "cho_mid": 4.5,
        "pro_range": (1.6, 2.0),
        "pro_mid": 1.8,
        "fat_range": (0.9, 0.9),
        "fat_mid": 0.9,
        "fluid_ml_per_kg": 40,
        "focus": "ดูแลน้ำดื่มและสุขภาวะทางเดินอาหาร (GI comfort) ระหว่างเดินทาง",
    },
}


def _round(value: float, digits: int = 2) -> float:
    quant = "0." + ("0" * digits) if digits > 0 else "0"
    return float(Decimal(str(value)).quantize(Decimal(quant), rounding=ROUND_HALF_UP))


def _snap_half(value: float) -> float:
    """Snap serving count cleanly to the nearest 0.5 Thai household unit."""
    snapped = round(value * 2) / 2
    return max(0.5, snapped)


@dataclass(frozen=True)
class RmrResult:
    rmr_kcal: float
    formula: str  # "CUNNINGHAM_1980" | "MIFFLIN_ST_JEOR"


def calculate_rmr(
    weight_kg: float,
    height_cm: float,
    age: int,
    sex: str,
    ffm_kg: float | None = None,
) -> RmrResult:
    """Calculate Resting Metabolic Rate.

    Uses Cunningham (1980) `500 + 22 * ffm_kg` when FFM is available,
    otherwise falls back to Mifflin-St Jeor.
    """
    if ffm_kg is not None and ffm_kg > 0:
        return RmrResult(
            rmr_kcal=_round(500.0 + (22.0 * float(ffm_kg)), 1),
            formula="CUNNINGHAM_1980",
        )

    base = (10.0 * float(weight_kg)) + (6.25 * float(height_cm)) - (5.0 * int(age))
    if sex.upper() == "MALE":
        rmr = base + 5.0
    elif sex.upper() == "FEMALE":
        rmr = base - 161.0
    else:
        raise ValueError(f"Unsupported biological_sex: {sex}")
    return RmrResult(rmr_kcal=_round(rmr, 1), formula="MIFFLIN_ST_JEOR")


def calculate_energy_availability(
    intake_kcal: float,
    eee_kcal: float,
    ffm_kg: float,
) -> dict[str, Any]:
    """Compute Energy Availability (kcal/kg FFM/day) and RED-S clinical risk flag."""
    if ffm_kg <= 0:
        raise ValueError("ffm_kg must be greater than zero")

    ea = _round((float(intake_kcal) - float(eee_kcal)) / float(ffm_kg), 2)
    if ea >= 45.0:
        status = "OPTIMAL"
        tone = "teal"
    elif ea >= 30.0:
        status = "CAUTION"
        tone = "amber"
    else:
        status = "LEA_RED_S_RISK"
        tone = "red"

    return {
        "ea_kcal_per_kg_ffm": ea,
        "status": status,
        "tone": tone,
        "intake_kcal": _round(intake_kcal, 1),
        "eee_kcal": _round(eee_kcal, 1),
        "ffm_kg": _round(ffm_kg, 2),
    }


def get_periodized_macro_targets(weight_kg: float, day_type: str) -> dict[str, Any]:
    """Return periodized g/kg and total daily macro/fluid targets for a Day Type."""
    key = day_type.upper()
    if key not in DAY_TYPE_PRESETS:
        raise ValueError(f"Unsupported day_type: {day_type}")
    preset = DAY_TYPE_PRESETS[key]
    w = float(weight_kg)

    cho_g_per_kg = float(preset["cho_mid"])
    pro_g_per_kg = float(preset["pro_mid"])
    fat_g_per_kg = float(preset["fat_mid"])

    cho_g = _round(w * cho_g_per_kg, 1)
    pro_g = _round(w * pro_g_per_kg, 1)
    fat_g = _round(w * fat_g_per_kg, 1)
    target_kcal = _round((cho_g * 4.0) + (pro_g * 4.0) + (fat_g * 9.0), 0)
    target_fluid_ml = int(round(w * int(preset["fluid_ml_per_kg"]) / 50) * 50)

    return {
        "day_type": key,
        "weight_kg": _round(w, 2),
        "target_cho_g_per_kg": cho_g_per_kg,
        "target_pro_g_per_kg": pro_g_per_kg,
        "target_fat_g_per_kg": fat_g_per_kg,
        "cho_range_g_per_kg": list(preset["cho_range"]),
        "pro_range_g_per_kg": list(preset["pro_range"]),
        "fat_range_g_per_kg": list(preset["fat_range"]),
        "target_cho_g": cho_g,
        "target_pro_g": pro_g,
        "target_fat_g": fat_g,
        "target_kcal": target_kcal,
        "target_fluid_ml": target_fluid_ml,
        "focus": preset["focus"],
    }


def calculate_protein_pacing(
    meals: list[dict[str, Any]],
    weight_kg: float,
) -> list[dict[str, Any]]:
    """Evaluate per-meal protein distribution against the 0.3–0.4 g/kg BW target."""
    w = float(weight_kg)
    min_g = _round(w * 0.3, 1)
    max_g = _round(w * 0.4, 1)
    results: list[dict[str, Any]] = []

    for meal in meals:
        items = meal.get("items") or []
        total_pro = sum(float(i.get("protein_g", 0) or 0) for i in items)
        g_per_kg = _round(total_pro / w, 2) if w > 0 else 0.0
        if g_per_kg >= 0.3 and g_per_kg <= 0.45:
            status = "OPTIMAL"
        elif g_per_kg < 0.3:
            status = "LOW"
        else:
            status = "HIGH"
        results.append(
            {
                "meal_slot": meal.get("meal_slot", "UNKNOWN"),
                "protein_g": _round(total_pro, 1),
                "g_per_kg": g_per_kg,
                "target_min_g": min_g,
                "target_max_g": max_g,
                "status": status,
            }
        )
    return results


def calculate_sweat_rate(
    pre_kg: float,
    post_kg: float,
    fluid_l: float,
    urine_l: float,
    duration_hr: float,
) -> dict[str, Any]:
    """Compute sweat rate (L/hr), dehydration %, and 125%–150% rehydration target."""
    if pre_kg <= 0 or duration_hr <= 0:
        raise ValueError("pre_kg and duration_hr must be greater than zero")

    loss_kg = float(pre_kg) - float(post_kg)
    dehydration_pct = _round((loss_kg / float(pre_kg)) * 100.0, 2)
    sweat_rate_l_hr = _round(
        (loss_kg + float(fluid_l) - float(urine_l)) / float(duration_hr), 2
    )
    rehydration_min_ml = max(0, round(loss_kg * 1000.0 * 1.25))
    rehydration_max_ml = max(0, round(loss_kg * 1000.0 * 1.50))

    return {
        "sweat_rate_l_hr": sweat_rate_l_hr,
        "dehydration_pct": dehydration_pct,
        "dehydration_alert": dehydration_pct > 2.0,
        "rehydration_target_ml": rehydration_min_ml,
        "rehydration_max_ml": rehydration_max_ml,
    }


def rescale_meal_plan_items(
    meals: list[dict[str, Any]],
    source_weight_kg: float,
    target_weight_kg: float,
) -> list[dict[str, Any]]:
    """Proportionally rescale meal plan items by target_weight / source_weight.

    Gram portions scale by the exact ratio; Thai household serving counts
    snap cleanly to 0.5 increments.
    """
    if source_weight_kg <= 0 or target_weight_kg <= 0:
        raise ValueError("source_weight_kg and target_weight_kg must be positive")

    ratio = float(target_weight_kg) / float(source_weight_kg)
    rescaled_meals: list[dict[str, Any]] = []

    for meal in meals:
        new_items: list[dict[str, Any]] = []
        for raw_item in meal.get("items") or []:
            item = dict(raw_item)
            if "portion_g" in item and item["portion_g"] is not None:
                item["portion_g"] = _round(float(item["portion_g"]) * ratio, 1)
            for macro_key in ("kcal", "protein_g", "carbs_g", "fat_g", "sodium_mg"):
                if macro_key in item and item[macro_key] is not None:
                    item[macro_key] = _round(float(item[macro_key]) * ratio, 2)
            if "servings_count" in item and item["servings_count"] is not None:
                snapped = _snap_half(float(item["servings_count"]) * ratio)
                item["servings_count"] = snapped
                unit_name = item.get("unit_name")
                if unit_name:
                    item["unit_label"] = f"{snapped:g} {unit_name}"
            item["scale_factor"] = _round(ratio, 3)
            new_items.append(item)

        new_meal = dict(meal)
        new_meal["items"] = new_items
        rescaled_meals.append(new_meal)

    return rescaled_meals
