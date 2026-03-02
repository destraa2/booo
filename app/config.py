from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"


@dataclass(slots=True)
class Config:
    telegram_token: str
    ai_provider: str
    openai_api_key: str
    openai_model: str
    gemini_api_key: str
    gemini_model: str
    database_path: str
    timezone: str
    reminder_water_enabled: bool
    reminder_meal_enabled: bool
    receipt_api_url: str
    receipt_api_token: str


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def load_config() -> Config:
    load_dotenv(ENV_FILE, override=False)

    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    ai_provider = os.getenv("AI_PROVIDER", "openai").strip().lower()
    openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
    gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not telegram_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required in environment.")

    if ai_provider not in {"openai", "gemini"}:
        raise RuntimeError("AI_PROVIDER must be either 'openai' or 'gemini'.")

    if ai_provider == "openai" and not openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is required when AI_PROVIDER=openai.")

    if ai_provider == "gemini" and not gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is required when AI_PROVIDER=gemini.")

    return Config(
        telegram_token=telegram_token,
        ai_provider=ai_provider,
        openai_api_key=openai_api_key,
        openai_model=os.getenv("OPENAI_VISION_MODEL", "gpt-4o-mini").strip(),
        gemini_api_key=gemini_api_key,
        gemini_model=os.getenv("GEMINI_VISION_MODEL", "gemini-2.0-flash").strip(),
        database_path=os.getenv("DATABASE_PATH", str(BASE_DIR / "bot.db")).strip(),
        timezone=os.getenv("BOT_TIMEZONE", "Europe/Moscow").strip(),
        reminder_water_enabled=_as_bool(os.getenv("REMINDER_WATER_ENABLED"), True),
        reminder_meal_enabled=_as_bool(os.getenv("REMINDER_MEAL_ENABLED"), True),
        receipt_api_url=os.getenv(
            "RECEIPT_API_URL", "https://proverkacheka.com/api/v1/check/get"
        ).strip(),
        receipt_api_token=os.getenv("RECEIPT_API_TOKEN", "").strip(),
    )
