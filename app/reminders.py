from __future__ import annotations

import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.database import Database


logger = logging.getLogger(__name__)


class ReminderService:
    def __init__(
        self,
        db: Database,
        bot: Bot,
        timezone: str,
        enable_water: bool = True,
        enable_meal: bool = True,
    ) -> None:
        self.db = db
        self.bot = bot
        self.scheduler = AsyncIOScheduler(timezone=timezone)
        self.enable_water = enable_water
        self.enable_meal = enable_meal

    def start(self) -> None:
        if self.enable_water:
            self.scheduler.add_job(
                self._send_water_reminder,
                CronTrigger(hour="10,13,16,19,21", minute=0),
                id="water_reminder",
                replace_existing=True,
            )
        if self.enable_meal:
            self.scheduler.add_job(
                self._send_meal_photo_reminder,
                CronTrigger(hour="13,20", minute=30),
                id="meal_photo_reminder",
                replace_existing=True,
            )
        if self.scheduler.get_jobs():
            self.scheduler.start()

    async def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    async def _send_water_reminder(self) -> None:
        users = await self.db.users_with_enabled_reminders()
        for user in users:
            if int(user.get("reminder_water", 1)) != 1:
                continue
            try:
                await self.bot.send_message(
                    chat_id=int(user["tg_id"]),
                    text="💧 Водный пит-стоп! Пара глотков воды сейчас = спасибо от организма вечером.",
                )
            except Exception as exc:  # pragma: no cover - network side effects
                logger.debug("Water reminder failed for %s: %s", user["tg_id"], exc)

    async def _send_meal_photo_reminder(self) -> None:
        users = await self.db.users_with_enabled_reminders()
        for user in users:
            if int(user.get("reminder_meal", 1)) != 1:
                continue
            tg_id = int(user["tg_id"])
            has_meal = await self.db.has_meal_today(tg_id)
            if has_meal:
                continue
            try:
                await self.bot.send_message(
                    chat_id=tg_id,
                    text=(
                        "📸 Если уже ел(а) — кинь фото тарелки, я посчитаю КБЖУ. "
                        "Бюджетный ЗОЖ любит дисциплину 😎"
                    ),
                )
            except Exception as exc:  # pragma: no cover - network side effects
                logger.debug("Meal reminder failed for %s: %s", tg_id, exc)
