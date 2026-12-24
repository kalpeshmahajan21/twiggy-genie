"""Search, menus and delivery time."""
import math

from app.db import transaction
from app.errors import ServiceError
from app.safety import blocked_reasons, dish_allergens

SPEED_KMPH = 25  # our estimate for a scooter in city traffic
DISHES_PER_RESTAURANT = 3


def distance_km(lat1, lng1, lat2, lng2):
    """Straight-line distance between two points on Earth (haversine formula)."""
    lat1, lng1, lat2, lng2 = map(math.radians, (lat1, lng1, lat2, lng2))
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(a))


def travel_minutes(km):
    return math.ceil(km / SPEED_KMPH * 60)


def add_travel(user, restaurant):
    km = distance_km(restaurant["lat"], restaurant["lng"], user["lat"], user["lng"])
    return {**restaurant, "travel_minutes": travel_minutes(km)}


def add_details(dish, restaurant):
    return {**dish, "allergens": dish_allergens(dish),
            "eta_minutes": dish["prep_minutes"] + restaurant["travel_minutes"]}


def matches_text(query, dish, restaurant):
    """True if every word is in the dish, restaurant or cuisine name. "biryanis" also finds "biryani"."""
    text = f"{dish['name']} {restaurant['name']} {restaurant['cuisine']}".lower()
    return all(word in text or word.removesuffix("s") in text for word in query.lower().split())


def matches_filters(dish, restaurant, filters, max_price):
    return (
        (not filters.query or matches_text(filters.query, dish, restaurant))
        and (not filters.veg_only or dish["veg_type"] == "veg")
        and (max_price is None or dish["price"] <= max_price)
        and (filters.max_eta_minutes is None or dish["eta_minutes"] <= filters.max_eta_minutes)
        and (filters.min_spice is None or dish["spice_level"] >= filters.min_spice)
        and (filters.max_spice is None or dish["spice_level"] <= filters.max_spice)
    )


def search_restaurants(user, filters):
    """Open restaurants in the user's city, best rated first, each with its best safe dishes."""
    max_price = filters.max_price or user["budget"]  # the request beats the profile
    with transaction() as conn:
        restaurants = conn.execute(
            "SELECT * FROM restaurants WHERE city = %s AND is_open "
            "AND (%s::text IS NULL OR lower(cuisine) = lower(%s)) AND rating >= %s",
            (user["city"], filters.cuisine, filters.cuisine, filters.min_rating or 0)).fetchall()
        dishes = conn.execute("SELECT * FROM dishes WHERE restaurant_id = ANY(%s)",
                              ([r["id"] for r in restaurants],)).fetchall()

    hits = {r["id"]: {**add_travel(user, r), "matching_dishes": []} for r in restaurants}
    for dish in dishes:
        restaurant = hits[dish["restaurant_id"]]
        dish = add_details(dish, restaurant)
        if matches_filters(dish, restaurant, filters, max_price) and not blocked_reasons(user, dish):
            restaurant["matching_dishes"].append(dish)

    found = [hit for hit in hits.values() if hit["matching_dishes"]]
    for hit in found:
        hit["matching_dishes"].sort(key=lambda d: (-d["rating"], d["eta_minutes"], d["id"]))
        del hit["matching_dishes"][DISHES_PER_RESTAURANT:]
    found.sort(key=lambda r: (-r["rating"], r["travel_minutes"], r["id"]))
    return {"restaurants": found[:filters.limit]}


def get_menu(user, restaurant_id):
    """The whole menu. Dishes this user cannot have are kept, but marked with the reason."""
    with transaction() as conn:
        restaurant = conn.execute("SELECT * FROM restaurants WHERE id = %s", (restaurant_id,)).fetchone()
        if restaurant is None:
            raise ServiceError("not_found", f"No restaurant with id {restaurant_id}", 404)
        dishes = conn.execute("SELECT * FROM dishes WHERE restaurant_id = %s ORDER BY id", (restaurant_id,)).fetchall()

    restaurant = add_travel(user, restaurant)
    menu = []
    for dish in dishes:
        reasons = blocked_reasons(user, dish)
        menu.append({**add_details(dish, restaurant), "can_order": not reasons, "blocked_reasons": reasons})
    return {"restaurant": restaurant, "dishes": menu}
