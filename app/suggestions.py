"""What to offer before the user asks: the usual dish, and dishes that fit the time of day in India.

The usual dish is checked again every time, because the profile, the menu or the opening can change."""
from datetime import datetime

from app import learned
from app.catalog import add_details, add_travel, cheapest_first, read_city, why_removed
from app.db import transaction
from app.meals import INDIA, meal_at
from app.models import SearchFilters
from app.safety import blocked_reasons

USUAL_AFTER = 2  # orders of the same dish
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


def suits_better(dish, distance_km, other):
    """Nearer, if the user shared a location. Then better rated, then cheaper."""
    return (-(distance_km or 0), dish["rating"], -dish["price"]) > (-(other["distance_km"] or 0), other["rating"], -other["price"])


def find_dishes(user, meal):
    """Up to 3 different dishes for this meal, the best rated first, or the nearest with a location. Same rules as in the search."""
    restaurants, dishes = read_city(user)
    best = {}  # dish name without the size -> its best rated dish
    for dish in dishes:
        name, restaurant = dish["name"].split(" (")[0], restaurants[dish["restaurant_id"]]
        if name not in MEAL_DISHES[meal]:
            continue
        dish = add_details(dish, restaurant)
        if why_removed(user, dish, restaurant, SearchFilters(), user["budget"]):
            continue
        if name not in best or suits_better(dish, restaurant["distance_km"], best[name]):
            best[name] = {"dish_id": dish["id"], "name": dish["name"], "restaurant": restaurant["name"], "price": dish["price"],
                          "rating": dish["rating"], "eta_minutes": dish["eta_minutes"], "distance_km": restaurant["distance_km"]}
    return sorted(best.values(), key=lambda dish: (dish["distance_km"] or 0, -dish["rating"], dish["eta_minutes"]))[:3]


def order_check(conn, user, dish_id, quantity):
    """This dish as the usual, with every reason why it cannot be ordered now."""
    dish = conn.execute("SELECT * FROM dishes WHERE id = %s", (dish_id,)).fetchone()
    restaurant = add_travel(user, conn.execute("SELECT * FROM restaurants WHERE id = %s", (dish["restaurant_id"],)).fetchone())

    reasons = blocked_reasons(user, dish)
    if not restaurant["is_open"]:
        reasons.append("the restaurant is closed now")
    if restaurant["city"] != user["city"]:
        reasons.append("the restaurant is in another city")
    if user["budget"] and dish["price"] * quantity > user["budget"]:
        reasons.append("it costs more than the budget in the profile")
    return {"dish_id": dish_id, "quantity": quantity, "name": dish["name"], "restaurant": restaurant["name"], "restaurant_id": restaurant["id"],
            "price": dish["price"], "eta_minutes": dish["prep_minutes"] + restaurant["travel_minutes"], "can_order": not reasons, "reasons": reasons}


def best_deal(conn, user, food):
    """The best deal for this kind of dish in the city, or None."""
    rows = conn.execute("SELECT d.* FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id WHERE r.city = %s AND r.is_open AND "
                        "split_part(d.name, ' (', 1) = %s", (user["city"], food)).fetchall()
    places = conn.execute("SELECT * FROM restaurants WHERE id = ANY(%s)", ([row["restaurant_id"] for row in rows],)).fetchall()
    places = {place["id"]: add_travel(user, place) for place in places}
    possible = [add_details(row, places[row["restaurant_id"]]) for row in rows]
    possible = [dish for dish in possible if not why_removed(user, dish, places[dish["restaurant_id"]], SearchFilters(), user["budget"])]
    return min(possible, key=cheapest_first, default=None)


def as_usual(conn, user, fact):
    """The dish to offer for something Genie learned: the one ordered most that is possible now."""
    dishes = fact["dishes"] if fact["what"] == "place" else fact["dishes"][:1]
    deal = best_deal(conn, user, fact["name"]) if fact["what"] == "food" else None
    if deal:
        dishes = [{"dish_id": deal["id"], "quantity": dishes[0]["quantity"]}]
    checked = [order_check(conn, user, **dish) for dish in dishes]
    usual = next((dish for dish in checked if dish["can_order"]), checked[0])
    return {**usual, "times_ordered": fact["times"], "learned": fact["what"]}


def find_usual(conn, user):
    """What the user agreed to call their usual, or else the dish they ordered most, with every reason why it cannot be ordered now.

    A habit counts only at its own meal. None if there is neither."""
    meal = meal_at(now())
    facts = [fact for fact in learned.saved(conn, user) if fact["what"] != "habit" or fact["meal"] == meal]
    facts.sort(key=lambda fact: ["habit", "dish", "place", "food"].index(fact["what"]))
    usuals = [as_usual(conn, user, fact) for fact in facts]
    if usuals:
        return next((usual for usual in usuals if usual["can_order"]), usuals[0])
    habit = conn.execute(
        "SELECT i.dish_id, count(*) AS times_ordered, (array_agg(i.quantity ORDER BY o.placed_at DESC))[1] AS quantity "
        "FROM order_items i JOIN orders o ON o.id = i.order_id WHERE o.user_id = %s AND o.cancelled_at IS NULL "
        "GROUP BY i.dish_id HAVING count(*) >= %s ORDER BY count(*) DESC, max(o.placed_at) DESC LIMIT 1",
        (user["id"], USUAL_AFTER)).fetchone()
    if habit is None:
        return None
    return {**order_check(conn, user, habit["dish_id"], habit["quantity"]), "times_ordered": habit["times_ordered"], "learned": None}


def usual_now(user):
    with transaction() as conn:
        return find_usual(conn, user)


def dessert_after(user):
    """A dish of the loved dessert place, right after a main dish. None if there is none, or if we offered one today."""
    fact = learned.is_on(user) and learned.loved_dessert_place(user)
    if not fact or learned.dessert_was_offered(user):
        return None
    with transaction() as conn:
        dish = as_usual(conn, user, fact)
    return dish if dish["can_order"] else None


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
