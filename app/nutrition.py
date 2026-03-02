from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


ACTIVITY_FACTORS: dict[str, float] = {
    "low": 1.2,
    "moderate": 1.46,
    "high": 1.7,
}

ACTIVITY_LABELS: dict[str, str] = {
    "low": "Низкая",
    "moderate": "Умеренная",
    "high": "Высокая",
}


PRICE_CATALOG: dict[str, dict[str, float | str]] = {
    "Гречка": {"price": 120.0, "unit": "kg"},
    "Овсянка": {"price": 110.0, "unit": "kg"},
    "Куриное филе": {"price": 420.0, "unit": "kg"},
    "Яйца": {"price": 12.0, "unit": "pc"},
    "Капуста": {"price": 65.0, "unit": "kg"},
    "Морковь": {"price": 60.0, "unit": "kg"},
    "Лук": {"price": 55.0, "unit": "kg"},
    "Картофель": {"price": 70.0, "unit": "kg"},
    "Свекла": {"price": 60.0, "unit": "kg"},
    "Кабачок": {"price": 140.0, "unit": "kg"},
    "Томат": {"price": 220.0, "unit": "kg"},
    "Огурец": {"price": 180.0, "unit": "kg"},
    "Перец сладкий": {"price": 280.0, "unit": "kg"},
    "Яблоко": {"price": 130.0, "unit": "kg"},
    "Банан": {"price": 140.0, "unit": "kg"},
    "Творог": {"price": 420.0, "unit": "kg"},
    "Кефир": {"price": 95.0, "unit": "l"},
    "Подсолнечное масло": {"price": 180.0, "unit": "l"},
    "Замороженные овощи": {"price": 210.0, "unit": "kg"},
}


SEASONAL_VEGETABLES: dict[int, list[str]] = {
    12: ["Капуста", "Морковь", "Свекла", "Картофель", "Замороженные овощи"],
    1: ["Капуста", "Морковь", "Свекла", "Картофель", "Замороженные овощи"],
    2: ["Капуста", "Морковь", "Свекла", "Картофель", "Замороженные овощи"],
    3: ["Капуста", "Морковь", "Картофель", "Свекла", "Огурец"],
    4: ["Капуста", "Огурец", "Томат", "Морковь", "Кабачок"],
    5: ["Огурец", "Томат", "Кабачок", "Перец сладкий", "Морковь"],
    6: ["Огурец", "Томат", "Кабачок", "Перец сладкий", "Капуста"],
    7: ["Огурец", "Томат", "Кабачок", "Перец сладкий", "Морковь"],
    8: ["Огурец", "Томат", "Кабачок", "Перец сладкий", "Капуста"],
    9: ["Капуста", "Морковь", "Картофель", "Свекла", "Томат"],
    10: ["Капуста", "Морковь", "Картофель", "Свекла", "Кабачок"],
    11: ["Капуста", "Морковь", "Картофель", "Свекла", "Замороженные овощи"],
}


@dataclass(slots=True)
class MealSuggestion:
    title: str
    ingredients: list[tuple[str, float, str]]
    calories: float
    proteins: float
    fats: float
    carbs: float

    @property
    def estimated_cost(self) -> float:
        return round(sum(ingredient_cost(*item) for item in self.ingredients), 2)


def _normalize_gender(gender_label: str) -> str:
    if "муж" in gender_label.lower():
        return "male"
    return "female"


def normalize_activity(activity_label: str) -> str:
    lowered = activity_label.lower()
    if "низ" in lowered:
        return "low"
    if "выс" in lowered:
        return "high"
    return "moderate"


def calculate_daily_targets(
    gender: str, age: int, weight_kg: float, height_cm: float, activity: str
) -> dict[str, float]:
    normalized_gender = _normalize_gender(gender)
    multiplier = ACTIVITY_FACTORS.get(activity, ACTIVITY_FACTORS["moderate"])
    if normalized_gender == "male":
        bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age + 5
    else:
        bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age - 161

    calories = max(1200.0, bmr * multiplier)
    proteins = max(60.0, weight_kg * 1.6)
    fats = max(40.0, weight_kg * 0.9)
    carbs = max(120.0, (calories - proteins * 4 - fats * 9) / 4)

    return {
        "calories": round(calories, 0),
        "proteins": round(proteins, 1),
        "fats": round(fats, 1),
        "carbs": round(carbs, 1),
    }


def budget_to_daily(budget_value: float, budget_period: str) -> float:
    period = budget_period.lower().strip()
    if "нед" in period or "week" in period:
        return round(budget_value / 7.0, 2)
    return round(budget_value / 30.0, 2)


def seasonal_products(reference_date: datetime | None = None) -> list[str]:
    today = reference_date or datetime.now()
    month = today.month
    return SEASONAL_VEGETABLES.get(month, SEASONAL_VEGETABLES[1])


def ingredient_cost(name: str, amount: float, unit: str) -> float:
    meta = PRICE_CATALOG.get(name)
    if not meta:
        return 0.0

    price = float(meta["price"])
    price_unit = str(meta["unit"])
    normalized_unit = unit.lower()

    if price_unit == "kg":
        if normalized_unit in {"г", "g"}:
            return price * (amount / 1000)
        if normalized_unit in {"кг", "kg"}:
            return price * amount
    elif price_unit == "l":
        if normalized_unit in {"мл", "ml"}:
            return price * (amount / 1000)
        if normalized_unit in {"л", "l"}:
            return price * amount
    elif price_unit == "pc":
        return price * amount

    return 0.0


def _meal_templates(seasonal: list[str], tier: str) -> list[MealSuggestion]:
    veg_a = seasonal[0]
    veg_b = seasonal[min(1, len(seasonal) - 1)]
    veg_c = seasonal[min(2, len(seasonal) - 1)]

    low = [
        MealSuggestion(
            title=f"Завтрак: гречка + яйцо + {veg_b.lower()}",
            ingredients=[("Гречка", 80, "г"), ("Яйца", 2, "шт"), (veg_b, 120, "г")],
            calories=420,
            proteins=21,
            fats=15,
            carbs=50,
        ),
        MealSuggestion(
            title=f"Обед: куриное филе + гречка + {veg_a.lower()}",
            ingredients=[
                ("Куриное филе", 180, "г"),
                ("Гречка", 90, "г"),
                (veg_a, 200, "г"),
                ("Подсолнечное масло", 10, "мл"),
            ],
            calories=620,
            proteins=52,
            fats=15,
            carbs=54,
        ),
        MealSuggestion(
            title=f"Ужин: омлет и салат из {veg_b.lower()} + {veg_c.lower()}",
            ingredients=[
                ("Яйца", 3, "шт"),
                (veg_b, 120, "г"),
                (veg_c, 120, "г"),
                ("Подсолнечное масло", 8, "мл"),
            ],
            calories=450,
            proteins=28,
            fats=27,
            carbs=21,
        ),
        MealSuggestion(
            title="Перекус: яблоко + кефир",
            ingredients=[("Яблоко", 180, "г"), ("Кефир", 250, "мл")],
            calories=220,
            proteins=8,
            fats=6,
            carbs=30,
        ),
    ]

    medium = [
        MealSuggestion(
            title=f"Завтрак: овсянка + яйцо + банан + {veg_b.lower()}",
            ingredients=[
                ("Овсянка", 70, "г"),
                ("Яйца", 2, "шт"),
                ("Банан", 120, "г"),
                (veg_b, 100, "г"),
            ],
            calories=510,
            proteins=23,
            fats=16,
            carbs=68,
        ),
        MealSuggestion(
            title=f"Обед: куриное филе + картофель + {veg_a.lower()}",
            ingredients=[
                ("Куриное филе", 190, "г"),
                ("Картофель", 220, "г"),
                (veg_a, 180, "г"),
                ("Подсолнечное масло", 10, "мл"),
            ],
            calories=630,
            proteins=50,
            fats=16,
            carbs=60,
        ),
        MealSuggestion(
            title=f"Ужин: творог + салат из {veg_b.lower()} и {veg_c.lower()}",
            ingredients=[("Творог", 180, "г"), (veg_b, 140, "г"), (veg_c, 140, "г")],
            calories=430,
            proteins=33,
            fats=14,
            carbs=26,
        ),
        MealSuggestion(
            title="Перекус: яблоко + кефир",
            ingredients=[("Яблоко", 160, "г"), ("Кефир", 250, "мл")],
            calories=210,
            proteins=8,
            fats=6,
            carbs=26,
        ),
    ]

    high = [
        MealSuggestion(
            title=f"Завтрак: овсянка + творог + {veg_b.lower()}",
            ingredients=[("Овсянка", 75, "г"), ("Творог", 120, "г"), (veg_b, 140, "г")],
            calories=470,
            proteins=30,
            fats=13,
            carbs=57,
        ),
        MealSuggestion(
            title=f"Обед: куриное филе + гречка + салат из {veg_a.lower()}",
            ingredients=[
                ("Куриное филе", 220, "г"),
                ("Гречка", 95, "г"),
                (veg_a, 200, "г"),
                ("Подсолнечное масло", 12, "мл"),
            ],
            calories=680,
            proteins=58,
            fats=18,
            carbs=58,
        ),
        MealSuggestion(
            title=f"Ужин: омлет + тушёные {veg_c.lower()}",
            ingredients=[
                ("Яйца", 3, "шт"),
                (veg_c, 200, "г"),
                (veg_b, 120, "г"),
                ("Подсолнечное масло", 8, "мл"),
            ],
            calories=480,
            proteins=28,
            fats=28,
            carbs=23,
        ),
        MealSuggestion(
            title="Перекус: банан + кефир",
            ingredients=[("Банан", 150, "г"), ("Кефир", 300, "мл")],
            calories=270,
            proteins=10,
            fats=8,
            carbs=39,
        ),
    ]

    if tier == "low":
        return low
    if tier == "medium":
        return medium
    return high


def generate_daily_plan(profile: dict[str, Any]) -> dict[str, Any]:
    daily_budget = budget_to_daily(float(profile["budget_value"]), str(profile["budget_period"]))
    seasonal = seasonal_products()

    if daily_budget < 280:
        tier = "low"
    elif daily_budget < 480:
        tier = "medium"
    else:
        tier = "high"

    meals = _meal_templates(seasonal, tier)
    shopping: dict[str, dict[str, float | str]] = {}

    for meal in meals:
        for name, amount, unit in meal.ingredients:
            entry = shopping.setdefault(name, {"amount": 0.0, "unit": unit})
            entry["amount"] = float(entry["amount"]) + amount
            if entry["unit"] != unit:
                entry["unit"] = unit

    shopping_rows: list[dict[str, Any]] = []
    total_cost = 0.0
    for item_name, payload in shopping.items():
        amount = float(payload["amount"])
        unit = str(payload["unit"])
        cost = ingredient_cost(item_name, amount, unit)
        total_cost += cost
        shopping_rows.append(
            {
                "name": item_name,
                "amount": round(amount, 1),
                "unit": unit,
                "price": round(cost, 2),
            }
        )

    meals_payload = [
        {
            "title": m.title,
            "ingredients": m.ingredients,
            "calories": m.calories,
            "proteins": m.proteins,
            "fats": m.fats,
            "carbs": m.carbs,
            "cost": round(m.estimated_cost, 2),
        }
        for m in meals
    ]

    return {
        "daily_budget": round(daily_budget, 2),
        "tier": tier,
        "meals": meals_payload,
        "shopping_list": sorted(shopping_rows, key=lambda x: x["name"]),
        "estimated_total_cost": round(total_cost, 2),
        "seasonal_products": seasonal,
        "price_reference": "Средние розничные цены РФ, ориентир на 2026 год.",
    }


def budget_tips(profile: dict[str, Any], plan_total: float) -> str:
    daily_budget = budget_to_daily(float(profile["budget_value"]), str(profile["budget_period"]))
    diff = round(daily_budget - plan_total, 2)

    if diff >= 0:
        line = f"Сегодня ты укладываешься в бюджет с запасом {diff:.0f} ₽."
    else:
        line = f"План превышает бюджет на {abs(diff):.0f} ₽ — сейчас всё подрежем без страданий."

    return (
        f"{line}\n"
        "Лайфхаки «дёшево и сердито»:\n"
        "• Покупай крупы и курицу оптом на неделю.\n"
        "• Сезонные овощи = меньше чек, больше витаминов.\n"
        "• 1–2 блюда готовь с запасом: экономит деньги и время."
    )


def format_progress_bar(current: float, target: float, width: int = 12) -> str:
    if target <= 0:
        return "░" * width + " 0%"
    ratio = max(0.0, min(current / target, 1.0))
    filled = int(ratio * width)
    bar = "█" * filled + "░" * (width - filled)
    return f"{bar} {int(ratio * 100)}%"


def progress_report(daily_totals: dict[str, float], targets: dict[str, float]) -> str:
    cal = format_progress_bar(float(daily_totals.get("calories", 0.0)), float(targets["calories"]))
    pro = format_progress_bar(float(daily_totals.get("proteins", 0.0)), float(targets["proteins"]))
    fat = format_progress_bar(float(daily_totals.get("fats", 0.0)), float(targets["fats"]))
    carb = format_progress_bar(float(daily_totals.get("carbs", 0.0)), float(targets["carbs"]))

    return (
        "📈 Прогресс дня:\n"
        f"Ккал: {cal}\n"
        f"Белки: {pro}\n"
        f"Жиры: {fat}\n"
        f"Углеводы: {carb}"
    )


def weekly_budget_challenge() -> list[dict[str, Any]]:
    return [
        {
            "name": "Боул из гречки и курицы",
            "cost": 97,
            "ingredients": "гречка, куриное филе, морковь, лук, специи",
            "tip": "Подавай в глубокой миске слоями — вид как в кафе.",
        },
        {
            "name": "Омлет-ролл с овощами",
            "cost": 84,
            "ingredients": "яйца, капуста, морковь, немного кефира",
            "tip": "Сверни рулетом и нарежь шайбами — выглядит как закуска ресторана.",
        },
        {
            "name": "Тёплый картофельный салат с курицей",
            "cost": 99,
            "ingredients": "картофель, куриное филе, огурец/капуста, масло",
            "tip": "Добавь зелень сверху: +100 к визуалу, +0 к бюджету.",
        },
    ]


def recipes_from_fridge(products: list[str]) -> list[str]:
    lowered = {item.lower() for item in products}
    recipes: list[str] = []

    if {"гречка", "куриное филе"}.issubset(lowered):
        recipes.append("🍲 Гречка с курицей и овощами на сковороде.")
    if "яйца" in lowered and ("капуста" in lowered or "огурец" in lowered):
        recipes.append("🍳 Фриттата с овощами из холодильника.")
    if "творог" in lowered and ("яблоко" in lowered or "банан" in lowered):
        recipes.append("🥣 Творожная миска с фруктом и щепоткой корицы.")
    if "картофель" in lowered and "лук" in lowered:
        recipes.append("🥔 Запечённый картофель с луком и специями.")

    if not recipes:
        recipes.append(
            "🧑‍🍳 Базовая идея: тарелка = белок + гарнир + овощи. Смешай доступные продукты по этой формуле."
        )

    return recipes
