from __future__ import annotations

from io import BytesIO
from typing import Any

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from app.ai_client import NutritionAI
from app.config import Config
from app.database import Database
from app.keyboards import (
    activity_keyboard,
    budget_actions_keyboard,
    budget_period_keyboard,
    gender_keyboard,
    main_menu_keyboard,
    photo_mode_keyboard,
)
from app.nutrition import (
    ACTIVITY_LABELS,
    budget_tips,
    calculate_daily_targets,
    format_progress_bar,
    generate_daily_plan,
    normalize_activity,
    progress_report,
    recipes_from_fridge,
    weekly_budget_challenge,
)
from app.receipt import decode_qr_local, fetch_receipt_items, parse_qr_meta


GENDER_OPTIONS = {"🙋‍♂️ Мужчина", "🙋‍♀️ Женщина"}
ACTIVITY_OPTIONS = {"🛋 Низкая", "🚶 Умеренная", "🏃 Высокая"}
PERIOD_OPTIONS = {"Неделя", "Месяц"}


class ProfileForm(StatesGroup):
    gender = State()
    age = State()
    weight = State()
    height = State()
    activity = State()
    budget_value = State()
    budget_period = State()


class PhotoForm(StatesGroup):
    waiting_photo = State()


def build_router(db: Database, ai: NutritionAI, config: Config) -> Router:
    router = Router()

    async def _show_main_menu(message: Message, first_time: bool = False) -> None:
        preface = (
            "Готово! Собрали твой профиль. Теперь питаться полезно можно без кредитки 💪"
            if first_time
            else "Главное меню на связи. Что качаем сегодня: бюджет, тарелку или статистику?"
        )
        await message.answer(
            preface,
            reply_markup=main_menu_keyboard().as_markup(resize_keyboard=True),
        )

    def _is_profile_complete(user: dict[str, Any] | None) -> bool:
        if not user:
            return False
        required_keys = [
            "gender",
            "age",
            "weight",
            "height",
            "activity",
            "budget_value",
            "budget_period",
            "target_calories",
        ]
        return all(user.get(key) is not None for key in required_keys)

    async def _require_profile(message: Message, state: FSMContext) -> dict[str, Any] | None:
        user = await db.get_user(message.from_user.id)
        if _is_profile_complete(user):
            return user
        await state.clear()
        await message.answer(
            "Сначала соберём мини-анкету, чтобы советы были не «пальцем в небо». Жми /start"
        )
        return None

    async def _download_photo_bytes(bot: Bot, message: Message) -> bytes:
        buffer = BytesIO()
        await bot.download(message.photo[-1], destination=buffer)
        return buffer.getvalue()

    def _targets_from_user(user: dict[str, Any]) -> dict[str, float]:
        return {
            "calories": float(user["target_calories"]),
            "proteins": float(user["target_proteins"]),
            "fats": float(user["target_fats"]),
            "carbs": float(user["target_carbs"]),
        }

    @router.message(CommandStart())
    async def cmd_start(message: Message, state: FSMContext) -> None:
        user = await db.get_user(message.from_user.id)
        if _is_profile_complete(user):
            await _show_main_menu(message)
            return

        await state.clear()
        await state.set_state(ProfileForm.gender)
        await message.answer(
            "Привет! Я твой бот-нутрициолог: считаю КБЖУ, экономлю бюджет и не занудствую 😎\n"
            "Для начала выбери пол:",
            reply_markup=gender_keyboard().as_markup(resize_keyboard=True),
        )

    @router.message(Command("help"))
    async def cmd_help(message: Message) -> None:
        await message.answer(
            "Что умею:\n"
            "• 🍽 Мой план на сегодня — бюджетное меню + список покупок.\n"
            "• 📸 Анализ по фото — КБЖУ, оценка тарелки, Food Mood, сканер чека.\n"
            "• 💰 Мой бюджет — контроль расходов и советы.\n"
            "• 📊 Статистика — прогресс по дню и неделе.\n\n"
            "Команды:\n"
            "/start — старт/переинициализация\n"
            "/reset — заполнить анкету заново\n"
            "/battle — челлендж «Обед до 100 ₽»",
            reply_markup=main_menu_keyboard().as_markup(resize_keyboard=True),
        )

    @router.message(Command("reset"))
    async def cmd_reset(message: Message, state: FSMContext) -> None:
        await state.clear()
        await state.set_state(ProfileForm.gender)
        await message.answer(
            "Ок, обновим профиль с нуля. Выбери пол:",
            reply_markup=gender_keyboard().as_markup(resize_keyboard=True),
        )

    @router.message(ProfileForm.gender)
    async def profile_gender(message: Message, state: FSMContext) -> None:
        if message.text not in GENDER_OPTIONS:
            await message.answer("Выбери вариант кнопкой, так точнее 🙌")
            return
        await state.update_data(gender=message.text)
        await state.set_state(ProfileForm.age)
        await message.answer("Возраст (полных лет):", reply_markup=ReplyKeyboardRemove())

    @router.message(ProfileForm.age)
    async def profile_age(message: Message, state: FSMContext) -> None:
        try:
            age = int(message.text.strip())
        except Exception:
            await message.answer("Нужна цифра, например: 29")
            return
        if age < 12 or age > 90:
            await message.answer("Введи возраст в диапазоне 12–90.")
            return
        await state.update_data(age=age)
        await state.set_state(ProfileForm.weight)
        await message.answer("Вес (кг), например 68.5:")

    @router.message(ProfileForm.weight)
    async def profile_weight(message: Message, state: FSMContext) -> None:
        try:
            weight = float(message.text.replace(",", ".").strip())
        except Exception:
            await message.answer("Напиши вес числом: 72 или 72.5")
            return
        if weight < 30 or weight > 250:
            await message.answer("Проверь значение веса (30–250 кг).")
            return
        await state.update_data(weight=weight)
        await state.set_state(ProfileForm.height)
        await message.answer("Рост (см), например 175:")

    @router.message(ProfileForm.height)
    async def profile_height(message: Message, state: FSMContext) -> None:
        try:
            height = float(message.text.replace(",", ".").strip())
        except Exception:
            await message.answer("Нужна цифра, например 168")
            return
        if height < 120 or height > 230:
            await message.answer("Рост обычно в диапазоне 120–230 см.")
            return
        await state.update_data(height=height)
        await state.set_state(ProfileForm.activity)
        await message.answer(
            "Уровень активности:",
            reply_markup=activity_keyboard().as_markup(resize_keyboard=True),
        )

    @router.message(ProfileForm.activity)
    async def profile_activity(message: Message, state: FSMContext) -> None:
        if message.text not in ACTIVITY_OPTIONS:
            await message.answer("Выбери активность кнопкой.")
            return
        activity = normalize_activity(message.text)
        await state.update_data(activity=activity)
        await state.set_state(ProfileForm.budget_value)
        await message.answer(
            "Супер! Теперь бюджет на еду: введи сумму в рублях (например, 9000).",
            reply_markup=ReplyKeyboardRemove(),
        )

    @router.message(ProfileForm.budget_value)
    async def profile_budget_value(message: Message, state: FSMContext) -> None:
        try:
            budget_value = float(message.text.replace(" ", "").replace(",", "."))
        except Exception:
            await message.answer("Введи сумму числом, например 12000")
            return
        if budget_value < 1000:
            await message.answer("Кажется, маловато. Введи более реалистичный бюджет.")
            return
        await state.update_data(budget_value=budget_value)
        await state.set_state(ProfileForm.budget_period)
        await message.answer(
            "Этот бюджет на неделю или на месяц?",
            reply_markup=budget_period_keyboard().as_markup(resize_keyboard=True),
        )

    @router.message(ProfileForm.budget_period)
    async def profile_budget_period(message: Message, state: FSMContext) -> None:
        if message.text not in PERIOD_OPTIONS:
            await message.answer("Выбери «Неделя» или «Месяц».")
            return

        raw = await state.get_data()
        targets = calculate_daily_targets(
            gender=str(raw["gender"]),
            age=int(raw["age"]),
            weight_kg=float(raw["weight"]),
            height_cm=float(raw["height"]),
            activity=str(raw["activity"]),
        )
        profile_payload = {
            "gender": raw["gender"],
            "age": int(raw["age"]),
            "weight": float(raw["weight"]),
            "height": float(raw["height"]),
            "activity": str(raw["activity"]),
            "budget_value": float(raw["budget_value"]),
            "budget_period": message.text,
            "target_calories": targets["calories"],
            "target_proteins": targets["proteins"],
            "target_fats": targets["fats"],
            "target_carbs": targets["carbs"],
        }
        await db.upsert_user_profile(message.from_user.id, profile_payload)
        await state.clear()

        await message.answer(
            "Профиль сохранён ✅\n"
            f"Твоя цель в день: ~{targets['calories']:.0f} ккал, "
            f"Б {targets['proteins']:.0f} / Ж {targets['fats']:.0f} / У {targets['carbs']:.0f}.",
            reply_markup=main_menu_keyboard().as_markup(resize_keyboard=True),
        )
        await _show_main_menu(message, first_time=True)

    @router.message(F.text == "🍽 Мой план на сегодня")
    async def today_plan(message: Message, state: FSMContext) -> None:
        user = await _require_profile(message, state)
        if not user:
            return

        plan = generate_daily_plan(user)
        meals_lines = []
        for idx, meal in enumerate(plan["meals"], start=1):
            meals_lines.append(
                f"{idx}. {meal['title']}\n"
                f"   КБЖУ: {meal['calories']:.0f}/{meal['proteins']:.0f}/"
                f"{meal['fats']:.0f}/{meal['carbs']:.0f} | ~{meal['cost']:.0f} ₽"
            )

        shopping_lines = [
            f"• {item['name']}: {item['amount']:.0f} {item['unit']} (~{item['price']:.0f} ₽)"
            for item in plan["shopping_list"]
        ]

        await message.answer(
            "🍽 Твой бюджетный план на сегодня:\n\n"
            + "\n".join(meals_lines)
            + "\n\n"
            f"Итоговая стоимость дня: ~{plan['estimated_total_cost']:.0f} ₽ "
            f"(лимит ~{plan['daily_budget']:.0f} ₽/день)\n"
            f"Сезонный акцент: {', '.join(plan['seasonal_products'][:4])}."
        )
        await message.answer(
            "🛒 Список покупок:\n"
            + "\n".join(shopping_lines)
            + f"\n\n{plan['price_reference']}",
            reply_markup=budget_actions_keyboard(),
        )

    @router.message(F.text == "💰 Мой бюджет")
    async def budget_view(message: Message, state: FSMContext) -> None:
        user = await _require_profile(message, state)
        if not user:
            return
        plan = generate_daily_plan(user)
        activity_label = ACTIVITY_LABELS.get(str(user["activity"]), "Умеренная")
        await message.answer(
            "💰 Профиль бюджета:\n"
            f"• Бюджет: {float(user['budget_value']):.0f} ₽ / {user['budget_period'].lower()}\n"
            f"• Уровень активности: {activity_label}\n"
            f"• Цель: {float(user['target_calories']):.0f} ккал/день\n"
            f"• Расчётная стоимость плана сегодня: ~{plan['estimated_total_cost']:.0f} ₽\n\n"
            f"{budget_tips(user, plan['estimated_total_cost'])}",
            reply_markup=budget_actions_keyboard(),
        )

    @router.message(F.text == "📊 Статистика")
    async def stats_view(message: Message, state: FSMContext) -> None:
        user = await _require_profile(message, state)
        if not user:
            return

        targets = _targets_from_user(user)
        daily = await db.get_daily_totals(message.from_user.id)
        weekly = await db.get_week_totals(message.from_user.id)
        week_days = await db.get_week_daily_calories(message.from_user.id)

        graph_lines = []
        for row in week_days:
            cal = float(row["calories"])
            graph_lines.append(
                f"{row['day'][-5:]} | {format_progress_bar(cal, targets['calories'], width=8)} ({cal:.0f} ккал)"
            )
        graph = "\n".join(graph_lines) if graph_lines else "Пока мало данных, добавь пару приёмов пищи 📸"

        await message.answer(
            "📊 Твоя статистика:\n"
            + progress_report(daily, targets)
            + "\n\n"
            f"За 7 дней: {weekly['calories']:.0f} ккал, "
            f"Б {weekly['proteins']:.0f} / Ж {weekly['fats']:.0f} / У {weekly['carbs']:.0f}\n"
            f"Залогировано приемов пищи: {weekly['meals_count']:.0f}\n\n"
            "Мини-график недели:\n"
            f"{graph}"
        )

    @router.message(F.text == "📸 Анализ по фото")
    async def photo_entry(message: Message, state: FSMContext) -> None:
        user = await _require_profile(message, state)
        if not user:
            return

        await state.set_state(PhotoForm.waiting_photo)
        await message.answer(
            "Выбери режим анализа и отправь фото 👇",
            reply_markup=photo_mode_keyboard(),
        )

    @router.callback_query(F.data.startswith("photo_mode:"))
    async def switch_photo_mode(callback: CallbackQuery, state: FSMContext) -> None:
        mode = callback.data.split(":", maxsplit=1)[1]
        await db.set_photo_mode(callback.from_user.id, mode)
        await state.set_state(PhotoForm.waiting_photo)

        mode_label = {
            "plate": "🍛 Режим «Анализ тарелки»",
            "mood": "🎨 Режим «Food Mood»",
            "receipt": "🧾 Режим «Сканер чека»",
        }.get(mode, "📸 Режим фото")
        if callback.message:
            await callback.message.answer(f"{mode_label} включен. Пришли фото.")
        await callback.answer()

    async def _battle_text() -> str:
        challenge = weekly_budget_challenge()
        lines = []
        for idx, recipe in enumerate(challenge, start=1):
            lines.append(
                f"{idx}) {recipe['name']} — {recipe['cost']} ₽\n"
                f"   Состав: {recipe['ingredients']}\n"
                f"   Подача: {recipe['tip']}"
            )
        return "⚔️ Битва за бюджет: «Обед как в ресторане до 100 ₽»\n\n" + "\n\n".join(lines)

    @router.callback_query(F.data == "budget:battle")
    async def budget_battle_callback(callback: CallbackQuery) -> None:
        if callback.message:
            await callback.message.answer(await _battle_text())
        await callback.answer("Челлендж на неделю открыт!")

    @router.message(Command("battle"))
    async def budget_battle_command(message: Message) -> None:
        await message.answer(await _battle_text())

    @router.callback_query(F.data == "budget:fridge")
    async def fridge_recipes(callback: CallbackQuery) -> None:
        products = await db.get_fridge_products(callback.from_user.id)
        recipes = recipes_from_fridge(products)
        items = ", ".join(products[:12]) if products else "холодильник пока пустой"
        if callback.message:
            await callback.message.answer(
                "🧊 Твои продукты:\n"
                f"{items}\n\n"
                "Идеи рецептов:\n"
                + "\n".join(f"• {recipe}" for recipe in recipes)
            )
        await callback.answer()

    @router.message(PhotoForm.waiting_photo, F.photo)
    async def photo_handler(message: Message, state: FSMContext, bot: Bot) -> None:
        user = await _require_profile(message, state)
        if not user:
            return

        mode = await db.get_photo_mode(message.from_user.id)
        photo_bytes = await _download_photo_bytes(bot, message)
        photo_id = message.photo[-1].file_id

        if mode == "mood":
            result = await ai.analyze_food_mood(photo_bytes)
            score = int(result.get("aesthetic_score", 7))
            note = str(result.get("mood_note", "Выглядит аппетитно!"))
            tip = str(result.get("style_tip", "Пара ярких деталей — и вау."))
            await db.save_food_mood(message.from_user.id, photo_id, note, score)
            await message.answer(
                "🎨 Food Mood записан!\n"
                f"Эстетика: {score}/10\n"
                f"{note}\n"
                f"Лайфхак подачи: {tip}"
            )
            return

        if mode == "receipt":
            qr_raw = decode_qr_local(photo_bytes)
            if not qr_raw:
                qr_raw = await ai.extract_receipt_qr(photo_bytes)
            if not qr_raw or qr_raw == "NOT_FOUND":
                await message.answer(
                    "QR не поймал 😕 Попробуй фото чека целиком, без бликов и чуть ближе."
                )
                return

            items = await fetch_receipt_items(
                qr_raw=qr_raw,
                api_url=config.receipt_api_url,
                api_token=config.receipt_api_token,
            )
            if not items:
                # OCR/vision-фолбэк: пытаемся достать позиции с фото самого чека.
                items = await ai.extract_receipt_items(photo_bytes)
            if not items:
                items = [{"name": "Продукты из чека", "quantity": ""}]

            await db.add_fridge_items(message.from_user.id, items, source="receipt")
            await db.save_receipt_scan(message.from_user.id, qr_raw, items)
            parsed = parse_qr_meta(qr_raw)
            meta_hint = (
                f"Дата: {parsed.get('t', 'н/д')}, сумма: {parsed.get('s', 'н/д')} ₽"
                if parsed
                else "QR сохранён."
            )
            await message.answer(
                "🧾 Чек обработан! Я добавил продукты в холодильник:\n"
                + "\n".join(
                    f"• {item['name']}" + (f" ({item['quantity']})" if item.get("quantity") else "")
                    for item in items[:12]
                )
                + f"\n\n{meta_hint}"
            )
            return

        # plate mode
        targets = _targets_from_user(user)
        daily_before = await db.get_daily_totals(message.from_user.id)
        result = await ai.analyze_plate(photo_bytes, user, targets, daily_before)

        calories = float(result.get("calories", 0.0))
        proteins = float(result.get("proteins", 0.0))
        fats = float(result.get("fats", 0.0))
        carbs = float(result.get("carbs", 0.0))
        health_score = str(result.get("health_score", "Полезно"))
        reason = str(result.get("reason", "Оценка без критики, просто курс на баланс."))
        advice = str(result.get("advice", "Добавь овощей — и будет вообще пушка!"))
        ingredients = result.get("ingredients", [])
        if not isinstance(ingredients, list):
            ingredients = [str(ingredients)]
        portion = float(result.get("portion_grams", 300))

        await db.add_meal(
            tg_id=message.from_user.id,
            meal_type="photo",
            calories=calories,
            proteins=proteins,
            fats=fats,
            carbs=carbs,
            verdict=health_score,
            note=reason,
            photo_file_id=photo_id,
        )

        daily_after = await db.get_daily_totals(message.from_user.id)
        await message.answer(
            "🍽 Разбор тарелки:\n"
            f"Ингредиенты: {', '.join(ingredients[:8])}\n"
            f"Порция: ~{portion:.0f} г\n"
            f"КБЖУ: {calories:.0f} / Б {proteins:.0f} / Ж {fats:.0f} / У {carbs:.0f}\n"
            f"Вердикт: {health_score}\n"
            f"Почему: {reason}\n"
            f"Совет: {advice}\n\n"
            f"{progress_report(daily_after, targets)}"
        )

    @router.message(F.photo)
    async def photo_without_mode(message: Message, state: FSMContext) -> None:
        user = await _require_profile(message, state)
        if not user:
            return
        await state.set_state(PhotoForm.waiting_photo)
        await message.answer(
            "Фото поймал! Нажми режим и отправь ещё раз, чтобы корректно обработать 👇",
            reply_markup=photo_mode_keyboard(),
        )

    @router.message()
    async def fallback(message: Message, state: FSMContext) -> None:
        user = await db.get_user(message.from_user.id)
        if not _is_profile_complete(user):
            await message.answer("Чтобы начать, нажми /start")
            return
        await state.clear()
        await message.answer(
            "Выбери действие кнопкой внизу 👇",
            reply_markup=main_menu_keyboard().as_markup(resize_keyboard=True),
        )

    return router
