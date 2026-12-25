"""30 days of made-up orders for "Try as a regular customer", because nobody can order for a month to see what Genie learns.

Every order is marked is_sample, and the profile calls it sample history."""
import secrets
from datetime import timedelta

from app.catalog import add_travel
from app.meals import INDIA

PICKED_BY_GENIE, SOMETIMES_CANCELLED = "Egg Fried Rice", "Kadai Paneer"  # neither may count as love

# (restaurant, dish, how it was chosen, hours of the day). One order for each hour in the list, spread over the 30 days.
HISTORY = [
    ("R043", "Butter Chicken", "dish", [13, 20, 21] * 4),  # a loved dish at one restaurant
    ("R073", "Dal Makhani", "dish", [13, 20] * 2),  # a loved restaurant: 11 orders, 3 different dishes
    ("R073", "Rogan Josh", "restaurant", [14, 21] * 2),
    ("R073", "Aloo Paratha", "dish", [12, 13, 20]),
    ("R055", "Gulab Jamun", "dish", [15, 21] * 3),  # a loved dessert place
    ("R055", "Chocolate Brownie", "dish", [16, 21, 22]),
    ("R055", "Fruit Custard", "restaurant", [15, 22]),
    ("R001", "Masala Dosa", "dish", [8] * 6),  # a habit: breakfast, from two places
    ("R085", "Masala Dosa", "dish", [9] * 5),
    ("R061", "Pav Bhaji", "dish_budget", [13, 18, 20, 18]),  # "pav bhaji under 200": the dish counts, not the restaurant
    ("R037", "Pav Bhaji", "dish_budget", [12, 17, 20]),
    ("R109", "Pav Bhaji", "dish_budget", [14, 19, 18]),
    ("R019", PICKED_BY_GENIE, "genie", [19, 20] * 5),
    ("R097", SOMETIMES_CANCELLED, "dish", [13, 20] * 5),
]
CANCELLED = 2  # of the last dish


def make(conn, user, now):
    """Save the orders for this new user, the newest one two days ago."""
    dishes = conn.execute("SELECT DISTINCT ON (restaurant_id, split_part(name, ' (', 1)) *, split_part(name, ' (', 1) AS food "
                          "FROM dishes ORDER BY restaurant_id, split_part(name, ' (', 1), id").fetchall()
    dishes = {(dish["restaurant_id"], dish["food"]): dish for dish in dishes}
    places = {row["id"]: add_travel(user, row) for row in conn.execute("SELECT * FROM restaurants").fetchall()}
    confirmations, orders, items = [], [], []
    for place, food, chosen, hours in HISTORY:
        dish, travel = dishes[place, food], places[place]["travel_minutes"]
        for number, hour in enumerate(hours):
            day = now.astimezone(INDIA) - timedelta(days=2 + number * 27 // len(hours))
            placed_at = day.replace(hour=hour, minute=10 + number)
            confirmation, order = "sample_" + secrets.token_hex(12), "SAMPLE-" + secrets.token_hex(6).upper()
            cancelled_at = placed_at if food == SOMETIMES_CANCELLED and number < CANCELLED else None
            confirmations.append((confirmation, user["id"], dish["price"], placed_at, placed_at, placed_at))
            orders.append((order, user["id"], place, confirmation, user["address"], dish["price"], dish["price"], dish["prep_minutes"],
                           dish["prep_minutes"] + travel, placed_at, cancelled_at, chosen))
            items.append((order, dish["id"], dish["name"], dish["price"]))
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO confirmations (id, user_id, cart_hash, total, is_second, created_at, expires_at, used_at) "
                           "VALUES (%s, %s, 'sample', %s, FALSE, %s, %s, %s)", confirmations)
        cursor.executemany("INSERT INTO orders (id, user_id, restaurant_id, confirmation_id, address, item_total, delivery_fee, tax, total, "
                           "prep_minutes, eta_minutes, placed_at, cancelled_at, chosen, is_sample) "
                           "VALUES (%s, %s, %s, %s, %s, %s, 0, 0, %s, %s, %s, %s, %s, %s, TRUE)", orders)
        cursor.executemany("INSERT INTO order_items (order_id, dish_id, name, unit_price, quantity) VALUES (%s, %s, %s, %s, 1)", items)
