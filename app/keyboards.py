from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


def main_menu_keyboard() -> ReplyKeyboardBuilder:
    builder = ReplyKeyboardBuilder()
    builder.row(
        KeyboardButton(text="🍽 Мой план на сегодня"),
        KeyboardButton(text="📸 Анализ по фото"),
    )
    builder.row(
        KeyboardButton(text="💰 Мой бюджет"),
        KeyboardButton(text="📊 Статистика"),
    )
    builder.adjust(2, 2)
    return builder


def gender_keyboard() -> ReplyKeyboardBuilder:
    builder = ReplyKeyboardBuilder()
    builder.row(
        KeyboardButton(text="🙋‍♂️ Мужчина"),
        KeyboardButton(text="🙋‍♀️ Женщина"),
    )
    return builder


def activity_keyboard() -> ReplyKeyboardBuilder:
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="🛋 Низкая"))
    builder.row(KeyboardButton(text="🚶 Умеренная"))
    builder.row(KeyboardButton(text="🏃 Высокая"))
    return builder


def budget_period_keyboard() -> ReplyKeyboardBuilder:
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="Неделя"))
    builder.row(KeyboardButton(text="Месяц"))
    return builder


def photo_mode_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🍛 Анализ тарелки", callback_data="photo_mode:plate")
    builder.button(text="🎨 Food Mood", callback_data="photo_mode:mood")
    builder.button(text="🧾 Сканер чека", callback_data="photo_mode:receipt")
    builder.adjust(1)
    return builder.as_markup()


def budget_actions_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⚔️ Битва за бюджет", callback_data="budget:battle")],
            [InlineKeyboardButton(text="🧊 Рецепты из холодильника", callback_data="budget:fridge")],
        ]
    )
