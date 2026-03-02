from __future__ import annotations

import base64
import json
from io import BytesIO
from typing import Any

import aiohttp
from openai import AsyncOpenAI
from PIL import Image, ImageOps


GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def compress_image_bytes(image_bytes: bytes, max_side: int = 1280, quality: int = 82) -> bytes:
    with Image.open(BytesIO(image_bytes)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((max_side, max_side))
        out = BytesIO()
        image.save(out, format="JPEG", quality=quality, optimize=True)
        return out.getvalue()


def _extract_openai_output_text(payload: Any) -> str:
    if hasattr(payload, "output_text") and payload.output_text:
        return str(payload.output_text)
    if isinstance(payload, dict):
        return str(payload.get("output_text", ""))
    return str(payload)


def _extract_gemini_output_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates", [])
    if not isinstance(candidates, list):
        return ""

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content", {})
        if not isinstance(content, dict):
            continue
        parts = content.get("parts", [])
        if not isinstance(parts, list):
            continue
        chunks: list[str] = []
        for part in parts:
            if isinstance(part, dict) and "text" in part:
                chunks.append(str(part["text"]))
        if chunks:
            return "".join(chunks)
    return ""


def _parse_json_response(text: str) -> dict[str, Any]:
    cleaned = text.strip().replace("\ufeff", "")
    if cleaned.startswith("```"):
        cleaned = cleaned.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or start >= end:
            raise
        return json.loads(cleaned[start : end + 1])


class NutritionAI:
    def __init__(
        self,
        provider: str,
        openai_api_key: str = "",
        openai_model: str = "gpt-4o-mini",
        gemini_api_key: str = "",
        gemini_model: str = "gemini-2.0-flash",
    ) -> None:
        normalized_provider = provider.strip().lower()
        if normalized_provider not in {"openai", "gemini"}:
            raise ValueError("provider must be openai or gemini")

        self.provider = normalized_provider
        self.openai_model = openai_model
        self.gemini_model = gemini_model
        self.gemini_api_key = gemini_api_key
        self.openai_client = (
            AsyncOpenAI(api_key=openai_api_key) if self.provider == "openai" else None
        )

    async def _generate_with_openai(
        self, prompt: str, image_bytes: bytes | None, temperature: float
    ) -> str:
        if self.openai_client is None:
            return ""

        content: list[dict[str, str]] = [{"type": "input_text", "text": prompt}]
        if image_bytes is not None:
            encoded = base64.b64encode(image_bytes).decode("utf-8")
            content.append(
                {
                    "type": "input_image",
                    "image_url": f"data:image/jpeg;base64,{encoded}",
                }
            )

        response = await self.openai_client.responses.create(
            model=self.openai_model,
            temperature=temperature,
            input=[{"role": "user", "content": content}],
        )
        return _extract_openai_output_text(response)

    async def _generate_with_gemini(
        self, prompt: str, image_bytes: bytes | None, temperature: float
    ) -> str:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        if image_bytes is not None:
            encoded = base64.b64encode(image_bytes).decode("utf-8")
            parts.append(
                {
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": encoded,
                    }
                }
            )

        payload = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": temperature},
        }
        endpoint = (
            f"{GEMINI_API_BASE}/{self.gemini_model}:generateContent?key={self.gemini_api_key}"
        )

        timeout = aiohttp.ClientTimeout(total=50)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(endpoint, json=payload) as response:
                if response.status >= 400:
                    text = await response.text()
                    raise RuntimeError(f"Gemini API error {response.status}: {text}")
                data = await response.json(content_type=None)
        if not isinstance(data, dict):
            return ""
        return _extract_gemini_output_text(data)

    async def _generate_text(
        self, prompt: str, image_bytes: bytes | None, temperature: float
    ) -> str:
        if self.provider == "openai":
            return await self._generate_with_openai(prompt, image_bytes, temperature)
        return await self._generate_with_gemini(prompt, image_bytes, temperature)

    async def analyze_plate(
        self,
        image_bytes: bytes,
        profile: dict[str, Any],
        targets: dict[str, float],
        daily_totals: dict[str, float],
    ) -> dict[str, Any]:
        compressed = compress_image_bytes(image_bytes)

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
        try:
            text = await self._generate_text(prompt, compressed, temperature=0.2)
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

        prompt = (
            "Оцени эстетичность подачи еды на фото для дневника Food Mood.\n"
            "Верни только JSON:\n"
            "{"
            '"aesthetic_score": число от 1 до 10,'
            '"mood_note": "короткая вдохновляющая фраза",'
            '"style_tip": "как улучшить подачу без доп. затрат"'
            "}"
        )
        try:
            text = await self._generate_text(prompt, compressed, temperature=0.4)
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
        prompt = (
            "Найди на фото QR-код чека и верни только строку с его содержимым. "
            "Если не найдено, верни строго NOT_FOUND."
        )
        try:
            raw = await self._generate_text(prompt, compressed, temperature=0)
            qr_text = raw.strip().replace("\n", "").replace('"', "").replace("`", "")
            return qr_text or "NOT_FOUND"
        except Exception:
            return "NOT_FOUND"

    async def extract_receipt_items(self, image_bytes: bytes) -> list[dict[str, str]]:
        compressed = compress_image_bytes(image_bytes, max_side=1280, quality=85)
        prompt = (
            "Ты анализируешь фото кассового чека. "
            "Верни строго JSON формата:\n"
            '{"items": [{"name": "...", "quantity": "..."}]}\n'
            "Если что-то нечитабельно — пропусти это. Никакого текста кроме JSON."
        )
        try:
            text = await self._generate_text(prompt, compressed, temperature=0)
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
