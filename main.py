from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.ai_client import NutritionAI
from app.config import load_config
from app.database import Database
from app.handlers import build_router
from app.reminders import ReminderService


async def run() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    config = load_config()
    db = Database(config.database_path)
    await db.init()

    bot = Bot(
        token=config.telegram_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    ai = NutritionAI(
        provider=config.ai_provider,
        openai_api_key=config.openai_api_key,
        openai_model=config.openai_model,
        gemini_api_key=config.gemini_api_key,
        gemini_model=config.gemini_model,
    )
    dp.include_router(build_router(db, ai, config))

    reminder_service = ReminderService(
        db=db,
        bot=bot,
        timezone=config.timezone,
        enable_water=config.reminder_water_enabled,
        enable_meal=config.reminder_meal_enabled,
    )

    async def on_startup(*_: object, **__: object) -> None:
        reminder_service.start()
        logging.info("Bot started successfully.")

    async def on_shutdown(*_: object, **__: object) -> None:
        await reminder_service.stop()
        await bot.session.close()
        logging.info("Bot shutdown completed.")

    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        if not bot.session.closed:
            await bot.session.close()


if __name__ == "__main__":
    asyncio.run(run())