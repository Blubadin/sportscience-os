"""Provider-agnostic Vision LLM Adapter (Gemini primary, OpenAI optional, Mock for CI)."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from app.core.config import settings


class DetectedFoodItem(BaseModel):
    label_th: str
    cooking_method: Literal[
        "STEAMED", "BOILED", "STIR_FRIED", "FRIED", "GRILLED", "RAW", "SOUP", "OTHER"
    ] = "OTHER"
    estimated_grams: float = Field(..., gt=0, le=3000)
    household_unit: str = "1 จาน"
    confidence: float = Field(..., ge=0.0, le=1.0)


class ClarificationOption(BaseModel):
    label: str
    fat_delta_g: float = Field(default=0.0, ge=-25.0, le=40.0)
    multiplier: float = Field(default=1.0, ge=0.1, le=2.0)


class ClarificationQuestion(BaseModel):
    id: str
    question_th: str
    options: list[ClarificationOption] = Field(..., min_length=2, max_length=4)


class VLMDecompositionResult(BaseModel):
    """Strict Pydantic schema for Stage 1 Visual Decomposition."""

    detected_items: list[DetectedFoodItem]
    clarification_questions: list[ClarificationQuestion] = Field(
        default_factory=list, max_length=2
    )
    overall_confidence: float = Field(..., ge=0.0, le=1.0)
    provider: str = "mock"


class VLMAdapter(ABC):
    @abstractmethod
    async def decompose_meal(
        self,
        *,
        meal_slot: str,
        raw_text: str | None = None,
        photo_url: str | None = None,
    ) -> VLMDecompositionResult:
        raise NotImplementedError


class MockVLMAdapter(VLMAdapter):
    """Deterministic adapter for offline development, tests, and CI."""

    async def decompose_meal(
        self,
        *,
        meal_slot: str,
        raw_text: str | None = None,
        photo_url: str | None = None,
    ) -> VLMDecompositionResult:
        hint = (raw_text or "").strip()
        if "ก๋วยเตี๋ยว" in hint:
            items = [
                DetectedFoodItem(
                    label_th="ก๋วยเตี๋ยวเส้นเล็กน้ำใส",
                    cooking_method="SOUP",
                    estimated_grams=380,
                    household_unit="1 ชาม",
                    confidence=0.86,
                )
            ]
            questions = [
                ClarificationQuestion(
                    id="portion_consumed",
                    question_th="ทานหมดชามไหม?",
                    options=[
                        ClarificationOption(label="หมด 100%", multiplier=1.0),
                        ClarificationOption(label="เหลือประมาณ 1/4", multiplier=0.75),
                        ClarificationOption(label="ทานครึ่งชาม", multiplier=0.5),
                    ],
                )
            ]
            confidence = 0.86
        else:
            items = [
                DetectedFoodItem(
                    label_th="ข้าวสวยหอมมะลิ",
                    cooking_method="STEAMED",
                    estimated_grams=180,
                    household_unit="3 ทัพพี",
                    confidence=0.91,
                ),
                DetectedFoodItem(
                    label_th="ข้าวผัดกะเพราอกไก่",
                    cooking_method="STIR_FRIED",
                    estimated_grams=140,
                    household_unit="1 ทัพพีพูน",
                    confidence=0.72,
                ),
            ]
            questions = [
                ClarificationQuestion(
                    id="oil_usage",
                    question_th="ผัดกะเพราจานนี้มีความมันระดับไหน?",
                    options=[
                        ClarificationOption(label="ผัดน้ำ/ไม่ใช้น้ำมัน", fat_delta_g=-7.0),
                        ClarificationOption(label="น้ำมันปกติร้านตามสั่ง", fat_delta_g=0.0),
                        ClarificationOption(label="ค่อนข้างมัน/มีน้ำมันนอง", fat_delta_g=10.0),
                    ],
                ),
                ClarificationQuestion(
                    id="portion_consumed",
                    question_th="ทานหมดจานไหม?",
                    options=[
                        ClarificationOption(label="หมด 100%", multiplier=1.0),
                        ClarificationOption(label="เหลือประมาณ 1/4", multiplier=0.75),
                        ClarificationOption(label="ทานครึ่งจาน", multiplier=0.5),
                    ],
                ),
            ]
            confidence = 0.78

        return VLMDecompositionResult(
            detected_items=items,
            clarification_questions=questions[:2],
            overall_confidence=confidence,
            provider="mock",
        )


class GeminiVLMAdapter(VLMAdapter):
    """Primary real VLM provider using Gemini 2.5 Flash REST API."""

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    async def decompose_meal(
        self,
        *,
        meal_slot: str,
        raw_text: str | None = None,
        photo_url: str | None = None,
    ) -> VLMDecompositionResult:
        prompt = (
            "คุณเป็นผู้ช่วยจำแนกอาหารไทยสำหรับนักโภชนาการกีฬา "
            "ห้ามเดาแคลอรีหรือสารอาหารเอง ตอบกลับเป็น JSON เท่านั้นตาม schema: "
            "{detected_items:[{label_th,cooking_method,estimated_grams,household_unit,confidence}],"
            "clarification_questions:[{id,question_th,options:[{label,fat_delta_g,multiplier}]}] (สูงสุด 2 ข้อ),"
            "overall_confidence}\n"
            f"Meal slot: {meal_slot}\nText note: {raw_text or '-'}\nPhoto URL: {photo_url or '-'}"
        )
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash:generateContent?key={self.api_key}"
        )
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
            )
            res.raise_for_status()
            body = res.json()
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
            parsed["provider"] = "gemini"
            return VLMDecompositionResult.model_validate(parsed)


class OpenAIVLMAdapter(VLMAdapter):
    """Optional OpenAI Vision adapter."""

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    async def decompose_meal(
        self,
        *,
        meal_slot: str,
        raw_text: str | None = None,
        photo_url: str | None = None,
    ) -> VLMDecompositionResult:
        prompt = (
            "Decompose this Thai athlete meal into strict JSON (no calorie guessing): "
            "{detected_items:[{label_th,cooking_method,estimated_grams,household_unit,confidence}],"
            "clarification_questions:[{id,question_th,options:[{label,fat_delta_g,multiplier}]}] (max 2),"
            "overall_confidence}. "
            f"Meal slot: {meal_slot}. Note: {raw_text or '-'}. Photo: {photo_url or '-'}"
        )
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            res.raise_for_status()
            text = res.json()["choices"][0]["message"]["content"]
            parsed = json.loads(text)
            parsed["provider"] = "openai"
            return VLMDecompositionResult.model_validate(parsed)


def get_vlm_adapter() -> VLMAdapter:
    provider = settings.ai_provider.lower()
    if provider == "gemini" and settings.gemini_api_key:
        return GeminiVLMAdapter(settings.gemini_api_key)
    if provider == "openai" and settings.openai_api_key:
        return OpenAIVLMAdapter(settings.openai_api_key)
    return MockVLMAdapter()
