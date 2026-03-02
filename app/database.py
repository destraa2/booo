from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import aiosqlite


class Database:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def init(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    tg_id INTEGER PRIMARY KEY,
                    gender TEXT,
                    age INTEGER,
                    weight REAL,
                    height REAL,
                    activity TEXT,
                    budget_value REAL,
                    budget_period TEXT,
                    target_calories REAL,
                    target_proteins REAL,
                    target_fats REAL,
                    target_carbs REAL,
                    photo_mode TEXT DEFAULT 'plate',
                    reminder_water INTEGER DEFAULT 1,
                    reminder_meal INTEGER DEFAULT 1,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS meals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tg_id INTEGER NOT NULL,
                    meal_type TEXT NOT NULL,
                    calories REAL NOT NULL,
                    proteins REAL NOT NULL,
                    fats REAL NOT NULL,
                    carbs REAL NOT NULL,
                    verdict TEXT,
                    note TEXT,
                    photo_file_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS food_mood (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tg_id INTEGER NOT NULL,
                    photo_file_id TEXT,
                    mood_note TEXT,
                    aesthetic_score INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS fridge_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tg_id INTEGER NOT NULL,
                    item_name TEXT NOT NULL,
                    quantity TEXT DEFAULT '',
                    source TEXT DEFAULT 'manual',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS receipt_scans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tg_id INTEGER NOT NULL,
                    qr_raw TEXT,
                    items_json TEXT DEFAULT '[]',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            await db.commit()

    async def upsert_user_profile(self, tg_id: int, profile: dict[str, Any]) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO users (
                    tg_id, gender, age, weight, height, activity,
                    budget_value, budget_period,
                    target_calories, target_proteins, target_fats, target_carbs,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(tg_id) DO UPDATE SET
                    gender=excluded.gender,
                    age=excluded.age,
                    weight=excluded.weight,
                    height=excluded.height,
                    activity=excluded.activity,
                    budget_value=excluded.budget_value,
                    budget_period=excluded.budget_period,
                    target_calories=excluded.target_calories,
                    target_proteins=excluded.target_proteins,
                    target_fats=excluded.target_fats,
                    target_carbs=excluded.target_carbs,
                    updated_at=CURRENT_TIMESTAMP;
                """,
                (
                    tg_id,
                    profile["gender"],
                    profile["age"],
                    profile["weight"],
                    profile["height"],
                    profile["activity"],
                    profile["budget_value"],
                    profile["budget_period"],
                    profile["target_calories"],
                    profile["target_proteins"],
                    profile["target_fats"],
                    profile["target_carbs"],
                ),
            )
            await db.commit()

    async def get_user(self, tg_id: int) -> dict[str, Any] | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM users WHERE tg_id = ?;", (tg_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def set_photo_mode(self, tg_id: int, mode: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO users (tg_id, photo_mode, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(tg_id) DO UPDATE SET
                    photo_mode=excluded.photo_mode,
                    updated_at=CURRENT_TIMESTAMP;
                """,
                (tg_id, mode),
            )
            await db.commit()

    async def get_photo_mode(self, tg_id: int) -> str:
        user = await self.get_user(tg_id)
        if not user:
            return "plate"
        return str(user.get("photo_mode") or "plate")

    async def add_meal(
        self,
        tg_id: int,
        meal_type: str,
        calories: float,
        proteins: float,
        fats: float,
        carbs: float,
        verdict: str = "",
        note: str = "",
        photo_file_id: str = "",
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO meals (
                    tg_id, meal_type, calories, proteins, fats, carbs,
                    verdict, note, photo_file_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    tg_id,
                    meal_type,
                    calories,
                    proteins,
                    fats,
                    carbs,
                    verdict,
                    note,
                    photo_file_id,
                ),
            )
            await db.commit()

    async def get_daily_totals(self, tg_id: int, date: datetime | None = None) -> dict[str, float]:
        target_date = (date or datetime.now()).strftime("%Y-%m-%d")
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT
                    COALESCE(SUM(calories), 0) AS calories,
                    COALESCE(SUM(proteins), 0) AS proteins,
                    COALESCE(SUM(fats), 0) AS fats,
                    COALESCE(SUM(carbs), 0) AS carbs
                FROM meals
                WHERE tg_id = ?
                  AND date(created_at) = date(?);
                """,
                (tg_id, target_date),
            )
            row = await cursor.fetchone()
            return {
                "calories": float(row["calories"]),
                "proteins": float(row["proteins"]),
                "fats": float(row["fats"]),
                "carbs": float(row["carbs"]),
            }

    async def get_week_totals(self, tg_id: int) -> dict[str, float]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT
                    COALESCE(SUM(calories), 0) AS calories,
                    COALESCE(SUM(proteins), 0) AS proteins,
                    COALESCE(SUM(fats), 0) AS fats,
                    COALESCE(SUM(carbs), 0) AS carbs,
                    COUNT(*) AS meals_count
                FROM meals
                WHERE tg_id = ?
                  AND datetime(created_at) >= datetime('now', '-7 day');
                """,
                (tg_id,),
            )
            row = await cursor.fetchone()
            return {
                "calories": float(row["calories"]),
                "proteins": float(row["proteins"]),
                "fats": float(row["fats"]),
                "carbs": float(row["carbs"]),
                "meals_count": float(row["meals_count"]),
            }

    async def get_week_daily_calories(self, tg_id: int) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT date(created_at) as day, COALESCE(SUM(calories), 0) as calories
                FROM meals
                WHERE tg_id = ?
                  AND datetime(created_at) >= datetime('now', '-7 day')
                GROUP BY date(created_at)
                ORDER BY day ASC;
                """,
                (tg_id,),
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def save_food_mood(
        self, tg_id: int, photo_file_id: str, mood_note: str, aesthetic_score: int
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO food_mood (tg_id, photo_file_id, mood_note, aesthetic_score)
                VALUES (?, ?, ?, ?);
                """,
                (tg_id, photo_file_id, mood_note, aesthetic_score),
            )
            await db.commit()

    async def add_fridge_items(
        self, tg_id: int, items: list[dict[str, str]], source: str = "receipt"
    ) -> None:
        if not items:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await db.executemany(
                """
                INSERT INTO fridge_items (tg_id, item_name, quantity, source)
                VALUES (?, ?, ?, ?);
                """,
                [
                    (tg_id, item.get("name", "").strip(), item.get("quantity", "").strip(), source)
                    for item in items
                    if item.get("name", "").strip()
                ],
            )
            await db.commit()

    async def get_fridge_products(self, tg_id: int, limit: int = 30) -> list[str]:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT item_name
                FROM fridge_items
                WHERE tg_id = ?
                ORDER BY created_at DESC
                LIMIT ?;
                """,
                (tg_id, limit),
            )
            rows = await cursor.fetchall()
            return [str(row[0]) for row in rows]

    async def save_receipt_scan(self, tg_id: int, qr_raw: str, items: list[dict[str, str]]) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO receipt_scans (tg_id, qr_raw, items_json)
                VALUES (?, ?, ?);
                """,
                (tg_id, qr_raw, json.dumps(items, ensure_ascii=False)),
            )
            await db.commit()

    async def users_with_enabled_reminders(self) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """
                SELECT tg_id, reminder_water, reminder_meal
                FROM users;
                """
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def has_meal_today(self, tg_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                SELECT EXISTS(
                    SELECT 1
                    FROM meals
                    WHERE tg_id = ?
                      AND date(created_at) = date('now')
                );
                """,
                (tg_id,),
            )
            row = await cursor.fetchone()
            return bool(row[0])
