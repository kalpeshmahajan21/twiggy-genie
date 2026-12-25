"""What to offer before the user asks: the usual dish, and dishes that fit the time of day in India.

The usual dish is checked again every time, because the profile, the menu or the opening can change."""
from datetime import datetime, timedelta, timezone

from app.catalog import add_details, read_city, why_removed
from app.db import transaction
from app.models import SearchFilters
from app.safety import blocked_reasons

USUAL_AFTER = 2  # orders of the same dish
INDIA = timezone(timedelta(hours=5, minutes=30))

# (first hour, meal). Before 6 in the morning it is still late night.
MEALS = [(6, "breakfast"), (11, "lunch"), (16, "snacks"), (19, "dinner"), (23, "late night")]

# Our own choice of dishes from the dataset. The code still checks each one for this user.
MEAL_DISHES = {
    "breakfast": ["Idli Sambar", "Masala Dosa", "Medu Vada", "Rava Upma", "Aloo Paratha"],
    "lunch": ["Veg Thali", "Chole Bhature", "Dal Makhani", "Lemon Rice", "Veg Dum Biryani", "Hyderabadi Chicken Biryani"],
    "snacks": ["Pani Puri", "Vada Pav", "Bhel Puri", "Pav Bhaji", "Dabeli", "Sprouts Chaat"],
    "dinner": ["Butter Chicken", "Paneer Butter Masala", "Kadai Paneer", "Rogan Josh", "Mutton Biryani", "Veg Dum Biryani",
               "Millet Khichdi", "Jeera Rice"],
    "late night": ["Veg Hakka Noodles", "Egg Fried Rice", "Chicken Kathi Roll", "Pav Bhaji", "Gulab Jamun", "Chocolate Brownie"],
}


def now():
    return datetime.now(INDIA)


def meal_at(moment):
    hour = moment.astimezone(INDIA).hour
    return next((meal for first_hour, meal in reversed(MEALS) if hour >= first_hour), "late night")


def find_dishes(user, meal):
    """Up to 3 different dishes for this meal, the best rated first. Same rules as in the search."""
    restaurants, dishes = read_city(user)
    best = {}  # dish name without the size -> its best rated dish
    for dish in dishes:
        name, restaurant = dish["name"].split(" (")[0], restaurants[dish["restaurant_id"]]
        if name not in MEAL_DISHES[meal]:
            continue
        dish = add_details(dish, restaurant)
        if why_removed(user, dish, restaurant, SearchFilters(), user["budget"]):
            continue
        if name not in best or (dish["rating"], -dish["price"]) > (best[name]["rating"], -best[name]["price"]):
            best[name] = {"dish_id": dish["id"], "name": dish["name"], "restaurant": restaurant["name"], "price": dish["price"],
                          "rating": dish["rating"], "eta_minutes": dish["eta_minutes"]}
    return sorted(best.values(), key=lambda dish: (-dish["rating"], dish["eta_minutes"]))[:3]


def find_usual(conn, user):
    """The dish this user ordered most, with every reason why it cannot be ordered now. None if there is no habit yet."""
    habit = conn.execute(
        "SELECT i.dish_id, count(*) AS times_ordered, (array_agg(i.quantity ORDER BY o.placed_at DESC))[1] AS quantity "
        "FROM order_items i JOIN orders o ON o.id = i.order_id WHERE o.user_id = %s AND o.cancelled_at IS NULL "
        "GROUP BY i.dish_id HAVING count(*) >= %s ORDER BY count(*) DESC, max(o.placed_at) DESC LIMIT 1",
        (user["id"], USUAL_AFTER)).fetchone()
    if habit is None:
        return None
    dish = conn.execute("SELECT * FROM dishes WHERE id = %s", (habit["dish_id"],)).fetchone()
    restaurant = conn.execute("SELECT * FROM restaurants WHERE id = %s", (dish["restaurant_id"],)).fetchone()

    reasons = blocked_reasons(user, dish)
    if not restaurant["is_open"]:
        reasons.append("the restaurant is closed now")
    if restaurant["city"] != user["city"]:
        reasons.append("the restaurant is in another city")
    if user["budget"] and dish["price"] * habit["quantity"] > user["budget"]:
        reasons.append("it costs more than the budget in the profile")
    return {**habit, "name": dish["name"], "restaurant": restaurant["name"], "price": dish["price"],
            "can_order": not reasons, "reasons": reasons}


def suggest(user):
    with transaction() as conn:
        usual = find_usual(conn, user)
    meal = meal_at(now())
    return {"usual": usual, "meal": meal, "dishes": find_dishes(user, meal)}


def meal_fact(suggested):
    """One line for the model. The dish names come from our own list, so they are trusted."""
    names = [dish["name"].split(" (")[0] for dish in suggested["dishes"]]
    if not names:
        return f"It is {suggested['meal']} time in India"
    return (f"It is {suggested['meal']} time in India. Good now: {', '.join(names)}. Use this only if the user asks what is "
            "good now or names this meal: then search for the first one. Any other vague request still gets one question")


def usual_fact(usual):
    """One line for the model. It has no dish or restaurant name, because names are not trusted text."""
    if usual is None:
        return "The user has no usual dish yet: no dish was ordered twice. If asked for the usual, say so and ask what they want"
    if not usual["can_order"]:
        return (f"The user's usual dish cannot be ordered now: {'; '.join(usual['reasons'])}. If asked for the usual, "
                "tell this reason and offer to find something else")
    return (f"The user's usual: dish_id {usual['dish_id']}, quantity {usual['quantity']}. We checked it now: safe and open. "
            "If the user asks for their usual, add exactly this dish without searching, then call preview_order")
