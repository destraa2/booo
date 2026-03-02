from __future__ import annotations

import base64
import json
from io import BytesIO
from typing import Any

from openai import AsyncOpenAI
from PIL import Image, ImageOps


def compress_image_bytes(image_bytes: bytes, max_side: int = 1280, quality: int = 82) -> bytes:
    with Image.open(BytesIO(image_bytes)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((max_side, max_side))
        out = BytesIO()
        image.save(out, format="JPEG", quality=quality, optimize=True)
        return out.getvalue()


def _extract_output_text(payload: Any) -> str:
    if hasattr(payload, "output_text") and payload.output_text:
        return str(payload.output_text)
    if isinstance(payload, dict):
        return str(payload.get("output_text", ""))
    return str(payload)


def _parse_json_response(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.replace("```json", "").replace("```", "").strip()
    return json.loads(cleaned)


class NutritionAI:
    def __init__(self, api_key: str, model: str) -> None:
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model

    async def analyze_plate(
        self,
        image_bytes: bytes,
        profile: dict[str, Any],
        targets: dict[str, float],
        daily_totals: dict[str, float],
    ) -> dict[str, Any]:
        compressed = compress_image_bytes(image_bytes)
        encoded = base64.b64encode(compressed).decode("utf-8")

        prompt = (
            "Ты диетолог. Проанализируй тарелку на фото.\n"
            "Верни только JSON без комментариев в формате:\n"
            "{"
            '"ingredients": ["..."],'
            '"portion_grams": 0,'
            '"calories": 0,'
            '"proteins": 0,'
            '"fats": 0,'
            '"carbs": 0,'
            '"health_score": "Полезно" или "Вредно",'
            '"reason": "...",'
            '"advice": "поддерживающий совет с легким юмором про дешево и сердито"'
            "}\n"
            "Оцени порцию реалистично. Контекст пользователя:\n"
            f"пол={profile.get('gender')}, возраст={profile.get('age')}, "
            f"вес={profile.get('weight')}кг, рост={profile.get('height')}см, "
            f"активность={profile.get('activity')}.\n"
            f"Цели КБЖУ: {targets}. Текущий прогресс за день: {daily_totals}."
        )

        response = await self.client.responses.create(
            model=self.model,
            temperature=0.2,
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {
                            "type": "input_image",
                            "image_url": f"data:image/jpeg;base64,{encoded}",
                        },
                    ],
                }
            ],
        )
        text = _extract_output_text(response)
        try:
            parsed = _parse_json_response(text)
        except Exception:
            parsed = {
                "ingredients": ["Не удалось уверенно распознать блюдо"],
                "portion_grams": 300,
                "calories": 450,
                "proteins": 20,
                "fats": 17,
                "carbs": 45,
                "health_score": "Полезно",
                "reason": "Оценка приблизительная, нужен более четкий кадр.",
                "advice": "Сделай фото сверху при хорошем свете — и я дам точнее, как шеф на бюджетке.",
            }
        return parsed

    async def analyze_food_mood(self, image_bytes: bytes) -> dict[str, Any]:
        compressed = compress_image_bytes(image_bytes, max_side=1024, quality=80)
        encoded = base64.b64encode(compressed).decode("utf-8")

        prompt = (
            "Оцени эстетичность подачи еды на фото для дневника Food Mood.\n"
            "Верни только JSON:\n"
            "{"
            '"aesthetic_score": число от 1 до 10,'
            '"mood_note": "короткая вдохновляющая фраза",'
            '"style_tip": "как улучшить подачу без доп. затрат"'
            "}"
        )

        response = await self.client.responses.create(
            model=self.model,
            temperature=0.4,
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {
                            "type": "input_image",
                            "image_url": f"data:image/jpeg;base64,{encoded}",
                        },
                    ],
                }
            ],
        )
        text = _extract_output_text(response)
        try:
            parsed = _parse_json_response(text)
        except Exception:
            parsed = {
                "aesthetic_score": 7,
                "mood_note": "Тарелка уже симпатичная — и кошелек не плакал!",
                "style_tip": "Попробуй контрастную тарелку и немного зелени сверху.",
            }
        return parsed

    async def extract_receipt_qr(self, image_bytes: bytes) -> str:
        compressed = compress_image_bytes(image_bytes, max_side=1280, quality=85)
        encoded = base64.b64encode(compressed).decode("utf-8")
        prompt = (
            "Найди на фото QR-код чека и верни только строку с его содержимым. "
            "Если не найдено, верни строго NOT_FOUND."
        )
        response = await self.client.responses.create(
            model=self.model,
            temperature=0,
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {
                            "type": "input_image",
                            "image_url": f"data:image/jpeg;base64,{encoded}",
                        },
                    ],
                }
            ],
        )
        qr_text = (
            _extract_output_text(response)
            .strip()
            .replace("\n", "")
            .replace('"', "")
            .replace("`", "")
        )
        return qr_text

    async def extract_receipt_items(self, image_bytes: bytes) -> list[dict[str, str]]:
        compressed = compress_image_bytes(image_bytes, max_side=1280, quality=85)
        encoded = base64.b64encode(compressed).decode("utf-8")
        prompt = (
            "Ты анализируешь фото кассового чека. "
            "Верни строго JSON формата:\n"
            '{"items": [{"name": "...", "quantity": "..."}]}\n'
            "Если что-то нечитабельно — пропусти это. Никакого текста кроме JSON."
        )
        response = await self.client.responses.create(
            model=self.model,
            temperature=0,
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {
                            "type": "input_image",
                            "image_url": f"data:image/jpeg;base64,{encoded}",
                        },
                    ],
                }
            ],
        )
        text = _extract_output_text(response)
        try:
            parsed = _parse_json_response(text)
            raw_items = parsed.get("items", [])
            items: list[dict[str, str]] = []
            if isinstance(raw_items, list):
                for item in raw_items[:30]:
                    if not isinstance(item, dict):
                        continue
                    name = str(item.get("name", "")).strip()
                    quantity = str(item.get("quantity", "")).strip()
                    if name:
                        items.append({"name": name, "quantity": quantity})
            return items
        except Exception:
            return []
