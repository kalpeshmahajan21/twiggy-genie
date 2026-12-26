"""The list of dishes on the screen after a search, and the one dish that Genie names.

The model gets only a few dishes. The screen gets every match that this user may order, after the same checks as an order.
Our code chooses the pick, not the model: the best rated one inside the budget, or the cheapest if the user wants that."""
import re

from app.catalog import add_details, in_a_name, matches_text, name_words, named_dish, nearest_ring, read_city, why_removed
from app.chat_rules import ANY_PRICE
from app.models import SearchFilters

SHOWN = 30
SORTS = {
    "top": lambda dish: (-dish["rating"], dish["price"], dish["eta_minutes"], dish["id"]),
    "low": lambda dish: (dish["rating"], dish["price"], dish["eta_minutes"], dish["id"]),
    "price": lambda dish: (dish["price"], -dish["rating"], dish["eta_minutes"], dish["id"]),
}
LOW_RATED = re.compile(r"\b(low|lowest|worst|kam)[ -](rated|ratings?)\b|कम (rating|रेटिंग)")
CHEAPEST = re.compile(r"\b(cheap|cheaper|cheapest|sast[aei]|(low|lowest|least|kam) (price|cost|daam|dam|kimat|keemat))\b"
                      r"|सस्त[ाेी]|चीप|कम (price|दाम|कीमत|क़ीमत|प्राइस)")


def sort_of(message):
    """How the user wants the list: "low" rated, lowest "price", or "top" rated if they say nothing."""
    text = message.lower()
    return "low" if LOW_RATED.search(text) else "price" if CHEAPEST.search(text) else "top"


def card(dish, place):
    return {"dish_id": dish["id"], "name": dish["name"], "veg_type": dish["veg_type"], "rating": dish["rating"], "price": dish["price"],
            "eta_minutes": dish["eta_minutes"], "restaurant": place["name"], "restaurant_rating": place["rating"],
            "distance_km": place["distance_km"]}


def make(title, dishes, places, budget, sort):
    """Returns (what the screen shows, the pick). Dishes over the budget come last, for the button that takes the budget away."""
    dishes = sorted(dishes, key=lambda dish: (budget is not None and dish["price"] > budget, SORTS[sort](dish)))
    pick = dishes[0] if dishes and (budget is None or dishes[0]["price"] <= budget) else None
    shown = {"title": title, "budget": budget, "sort": sort, "pick": pick and pick["id"],
             "dishes": [card(dish, places[dish["restaurant_id"]]) for dish in dishes[:SHOWN]]}
    return shown, pick and {**pick, "restaurant": places[pick["restaurant_id"]]["name"]}


def search(user, args, message, close=()):
    """Every match for these search words. close: ids of the dishes we offer because the city has no match."""
    filters = SearchFilters(**{key: value for key, value in args.items() if key in SearchFilters.model_fields})
    budget = filters.max_price or user["budget"]
    if budget == ANY_PRICE:
        budget = None
    places, rows = read_city(user, None if close else filters.cuisine)
    dishes = [add_details(row, places[row["restaurant_id"]]) for row in rows]
    if close:
        dishes = [dish for dish in dishes if dish["id"] in close]
    elif filters.query:
        dishes = [dish for dish in dishes if matches_text(filters.query, dish, places[dish["restaurant_id"]])]
        if in_a_name(filters.query, rows):
            dishes = [dish for dish in dishes if name_words(filters.query) <= name_words(dish["name"])]
        wanted = named_dish(filters.query, rows)
        dishes = [dish for dish in dishes if name_words(dish["name"]) == wanted] or dishes
    dishes = [dish for dish in dishes if not why_removed(user, dish, places[dish["restaurant_id"]], filters, None)]
    near = {place["id"] for place in nearest_ring(user, [places[id] for id in {dish["restaurant_id"] for dish in dishes}])[0]}
    dishes = [dish for dish in dishes if dish["restaurant_id"] in near]
    words = (filters.query or filters.cuisine or "dishes").title()
    title = f"Close to {words}" if close else f"{words} in {user['city']}"
    return make(title, dishes, places, budget, sort_of(message))


def menu(user, result, message):
    """The dishes of one restaurant. result is the answer of get_menu, where every dish is already checked."""
    place = {"distance_km": None, **result["restaurant"]}
    dishes = [{**dish, "restaurant_id": place["id"]} for dish in result["dishes"] if dish["can_order"]] if place["is_open"] else []
    return make(place["name"], dishes, {place["id"]: place}, user["budget"], sort_of(message))
