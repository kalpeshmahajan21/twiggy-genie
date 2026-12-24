"""Create the tables and load the dataset. Safe to run again: python -m app.seed"""
import json
from pathlib import Path

from app.db import close_pool, transaction

APP_DIR = Path(__file__).parent
DATA_DIR = APP_DIR.parent / "data" / "twiggy_genie_v1"

RESTAURANT_FIELDS = ["id", "name", "city", "cuisine", "description", "lat", "lng",
                     "rating", "open_hours", "is_open", "price_band"]
DISH_FIELDS = ["id", "restaurant_id", "name", "veg_type", "jain_friendly", "spice_level",
               "allergens", "price", "prep_minutes", "rating"]


def read_rows(filename):
    return json.loads((DATA_DIR / filename).read_text(encoding="utf-8"))


def save_rows(cursor, table, fields, rows):
    # Table and field names come from the constants above, never from a user.
    placeholders = ", ".join(f"%({field})s" for field in fields)
    updates = ", ".join(f"{field} = EXCLUDED.{field}" for field in fields if field != "id")
    cursor.executemany(
        f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({placeholders}) "
        f"ON CONFLICT (id) DO UPDATE SET {updates}",
        rows,
    )


def seed():
    restaurants = read_rows("restaurants.json")
    dishes = read_rows("dishes.json")
    for dish in dishes:
        dish.setdefault("allergens", None)  # missing means unknown, not "none"
    with transaction() as conn:
        conn.execute((APP_DIR / "schema.sql").read_text(encoding="utf-8"))
        with conn.cursor() as cursor:
            save_rows(cursor, "restaurants", RESTAURANT_FIELDS, restaurants)
            save_rows(cursor, "dishes", DISH_FIELDS, dishes)
    return len(restaurants), len(dishes)


if __name__ == "__main__":
    print("Loaded %d restaurants and %d dishes" % seed())
    close_pool()
