"""Match AI food labels to `food_items` without ever guessing a different dish.

Only an exact name or an approved alias counts towards nutrition totals. Trigram
similarity is used solely to offer suggestions that the athlete must pick explicitly.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FoodItem

MIN_SUGGESTION_SIMILARITY = 0.3
MAX_SUGGESTIONS = 3

# Everyday names for the same food in the same state. Never map one dish to another.
FOOD_ALIASES = {
    "ข้าวสวย": "ข้าวสวยหอมมะลิ",
    "ข้าวเปล่า": "ข้าวสวยหอมมะลิ",
    "ข้าวหอมมะลิ": "ข้าวสวยหอมมะลิ",
    "ข้าวเหนียว": "ข้าวเหนียวนึ่ง",
    "ข้าวกล้อง": "ข้าวกล้องหุงสุก",
    "ไข่ต้ม": "ไข่ต้มสุก",
}


# Sara am typed as nikhahit + sara aa, with an optional tone mark in between.
_SPLIT_SARA_AM_RE = re.compile("\u0e4d([\u0e48-\u0e4b]?)\u0e32")


def normalize_food_name(value: str) -> str:
    """Ignore spacing, case and the split spelling of Thai sara am."""
    text = _SPLIT_SARA_AM_RE.sub("\\1\u0e33", unicodedata.normalize("NFC", value))
    return "".join(text.split()).lower()


async def find_exact_food(session: AsyncSession, label: str) -> FoodItem | None:
    name = normalize_food_name(label)
    if not name:
        return None
    name = normalize_food_name(FOOD_ALIASES.get(name, name))

    def normalized(column):
        return func.lower(func.regexp_replace(column, r"\s+", "", "g"))

    res = await session.execute(
        select(FoodItem)
        .where(
            or_(
                normalized(FoodItem.name_th) == name,
                normalized(FoodItem.name_en) == name,
            )
        )
        # Prefer the organization's own recipe; RLS already hides other organizations.
        .order_by(FoodItem.organization_id.is_(None), FoodItem.name_th, FoodItem.id)
        .limit(1)
    )
    return res.scalar_one_or_none()


async def suggest_foods(session: AsyncSession, label: str) -> list[dict[str, Any]]:
    term = label.strip()
    if not term:
        return []
    similarity = func.similarity(FoodItem.name_th, term)
    res = await session.execute(
        select(FoodItem.id, FoodItem.name_th)
        .where(similarity >= MIN_SUGGESTION_SIMILARITY)
        .order_by(desc(similarity), FoodItem.name_th)
        .limit(MAX_SUGGESTIONS)
    )
    return [{"food_item_id": str(row.id), "name_th": row.name_th} for row in res]
