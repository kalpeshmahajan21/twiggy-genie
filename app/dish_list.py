"""The list of dishes on the screen after a search, and the one dish that Genie names.

The model gets only a few dishes. The screen gets every match that this user may order, after the same checks as an order.
Our code chooses the pick, not the model: the best rated one inside the budget, or the cheapest if the user wants that."""
import re

from app.catalog import add_details, close_dishes, in_a_name, ingredient_rank, matches_text, name_words, named_dish, nearest_ring, read_city, why_removed
from app import leave_out
from app.chat_rules import ANY_PRICE
from app.models import SearchFilters

SHOWN = 30
SORTS = {
    "top": lambda dish: (-dish["rating"], dish["price"], dish["eta_minutes"], dish["id"]),
    "low": lambda dish: (dish["rating"], dish["price"], dish["eta_minutes"], dish["id"]),
    "price": lambda dish: (dish["price"], -dish["rating"], dish["eta_minutes"], dish["id"]),
}
KINDS = {  # what the user can ask for instead of naming one, and the tags on the cards
    "best": SORTS["top"],
    "cheapest": SORTS["price"],
    "fastest": lambda dish: (dish["eta_minutes"], *SORTS["top"](dish)),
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
            "eta_minutes": dish["eta_minutes"], "restaurant": place["name"], "restaurant_id": dish["restaurant_id"], "restaurant_rating": place["rating"],
            "distance_km": place["distance_km"], "km": place["km"]}


def by(kind, dishes):
    return min(dishes, key=lambda dish: KINDS[kind]({**dish, "id": dish["dish_id"]}))


def first_cards(dishes):
    """The best rated, the cheapest and the fastest dish go first, because Genie names them. Whoever wants the lowest price gets the cheapest one before the best rated one."""
    if not dishes:
        return []
    order = sorted(KINDS, key=lambda kind: by(kind, dishes) is not dishes[0])  # the first dish stays the first
    first = {dish["dish_id"]: dish for dish in (by(kind, dishes) for kind in order)}
    return [*first.values(), *(dish for dish in dishes if dish["dish_id"] not in first)]


def make(title, dishes, places, budget, sort, wish=None):
    """Returns (what the screen shows, the pick). "fitting" is every dish inside the budget, for choices.py. Dishes over the budget come last, for the button that takes the budget away.
    wish: the city does not have this, so dishes with the same ingredient come first."""
    dishes = sorted(dishes, key=lambda dish: (budget is not None and dish["price"] > budget, ingredient_rank(wish, dish["name"]), SORTS[sort](dish)))
    pick = dishes[0] if dishes and (budget is None or dishes[0]["price"] <= budget) else None
    fitting = [card(dish, places[dish["restaurant_id"]]) for dish in dishes if budget is None or dish["price"] <= budget]
    over = [card(dish, places[dish["restaurant_id"]]) for dish in dishes[len(fitting):]]
    # For "low rated" and for something close, Genie names only the first one.
    cards = fitting if wish or sort == "low" else first_cards(fitting)
    shown = {"title": title, "budget": budget, "sort": sort, "pick": pick and pick["id"],
             "dishes": [*cards, *over][:SHOWN], "fitting": fitting}
    return shown, pick and {**pick, "restaurant": places[pick["restaurant_id"]]["name"]}


def search(user, args, message, close=False):
    """Every match for these search words. close: the city has no match, so we show every close dish."""
    filters = SearchFilters(**{key: value for key, value in args.items() if key in SearchFilters.model_fields})
    budget = filters.max_price or user["budget"]
    if budget == ANY_PRICE:
        budget = None
    wanted = None  # the words of a dish that exists here under exactly this name
    places, rows = read_city(user, None if close else filters.cuisine)
    dishes = [add_details(row, places[row["restaurant_id"]]) for row in rows]
    if close:
        ids = {dish["id"] for dish in close_dishes(user, filters, budget)}
        dishes = [dish for dish in dishes if dish["id"] in ids]
    elif filters.query:
        dishes = [dish for dish in dishes if matches_text(filters.query, dish, places[dish["restaurant_id"]])]
        if in_a_name(filters.query, rows):
            dishes = [dish for dish in dishes if name_words(filters.query) <= name_words(dish["name"])]
        wanted = named_dish(filters.query, rows)
    out = leave_out.read(message)
    dishes = [dish for dish in dishes if out.keeps(dish) and not why_removed(user, dish, places[dish["restaurant_id"]], filters, None)]
    if wanted:
        named = [dish for dish in dishes if name_words(dish["name"]) == wanted]
        if not any(budget is None or dish["price"] <= budget for dish in named):  # not possible now, so the similar ones are shown too
            close = not named
            named += [dish for dish in dishes if dish not in named and (budget is None or dish["price"] <= budget)]
        dishes = named
    near = {place["id"] for place in nearest_ring(user, [places[id] for id in {dish["restaurant_id"] for dish in dishes}])[0]}
    dishes = [dish for dish in dishes if dish["restaurant_id"] in near]
    words = (filters.query or filters.cuisine or "dishes").title()
    title = f"Close to {words}" if close else f"{words} in {user['city']}"
    shown, pick = make(title, dishes, places, budget, sort_of(message), wish=filters.query if close else None)
    # Without a location the way starts at the city centre, whatever street is in the profile. So the page says so
    return {**shown, "query": filters.query, "measured_from": None if user["located"] else f"{user['city']} city centre"}, pick


def menu(user, result, message):
    """The dishes of one restaurant. result is the answer of get_menu, where every dish is already checked."""
    place = {"distance_km": None, **result["restaurant"]}  # with "km" from agent.py
    dishes = [{**dish, "restaurant_id": place["id"]} for dish in result["dishes"] if dish["can_order"]] if place["is_open"] else []
    return make(place["name"], dishes, {place["id"]: place}, user["budget"], sort_of(message))
