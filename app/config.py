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
    openai_api_key: str
    openai_model: str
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
    openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()

    if not telegram_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required in environment.")

    if not openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is required in environment.")

    return Config(
        telegram_token=telegram_token,
        openai_api_key=openai_api_key,
        openai_model=os.getenv("OPENAI_VISION_MODEL", "gpt-4o-mini").strip(),
        database_path=os.getenv("DATABASE_PATH", str(BASE_DIR / "bot.db")).strip(),
        timezone=os.getenv("BOT_TIMEZONE", "Europe/Moscow").strip(),
        reminder_water_enabled=_as_bool(os.getenv("REMINDER_WATER_ENABLED"), True),
        reminder_meal_enabled=_as_bool(os.getenv("REMINDER_MEAL_ENABLED"), True),
        receipt_api_url=os.getenv(
            "RECEIPT_API_URL", "https://proverkacheka.com/api/v1/check/get"
        ).strip(),
        receipt_api_token=os.getenv("RECEIPT_API_TOKEN", "").strip(),
    )
