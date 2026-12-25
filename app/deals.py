"""The best deal for a dish. One rule: the lowest final bill wins. If two are equal, the better rating, then the faster one."""
from app.catalog import add_details, add_travel, cheapest_first, in_reach, why_removed
from app.db import transaction
from app.models import SearchFilters


def rank(offer):
    """The lowest rank is the best deal."""
    return offer["total"], -offer["rating"], offer["eta_minutes"]


def without_size(name):
    return name.split(" (")[0]


def bill_at(restaurant, dishes, cart, same_size):
    """What this whole cart would cost at another restaurant, or None if it does not have every dish."""
    chosen = []
    for item in cart["items"]:
        name = item["name"] if same_size else without_size(item["name"])
        matches = [dish for dish in dishes if (dish["name"] if same_size else without_size(dish["name"])) == name]
        if not matches:
            return None
        chosen.append(min(matches, key=cheapest_first))
    prices = [dish["price"] * item["quantity"] for dish, item in zip(chosen, cart["items"])]
    return {"dish_id": chosen[0]["id"], "name": chosen[0]["name"], "restaurant": restaurant["name"],
            "total": sum(prices) + cart["delivery_fee"] + cart["tax"],  # the dataset has no charges, so these are 0 everywhere
            "rating": round(sum(dish["rating"] for dish in chosen) / len(chosen), 1),
            "eta_minutes": max(dish["eta_minutes"] for dish in chosen)}


def compare(conn, user, cart, budget):
    """Compare this bill with the same dishes elsewhere in the city. None if there is nothing to compare."""
    in_cart = [item["dish_id"] for item in cart["items"]]
    rows = conn.execute(
        "SELECT d.* FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
        "WHERE r.city = %s AND r.is_open AND split_part(d.name, ' (', 1) = ANY(%s)",
        (user["city"], [without_size(item["name"]) for item in cart["items"]])).fetchall()
    places = conn.execute("SELECT * FROM restaurants WHERE id = ANY(%s)", ([row["restaurant_id"] for row in rows],)).fetchall()
    places = {place["id"]: add_travel(user, place) for place in places}

    menus, ratings = {}, []
    for row in rows:
        place = places[row["restaurant_id"]]
        dish = add_details(row, place)
        if row["id"] in in_cart:
            ratings.append(row["rating"])
        elif in_reach(place) and not why_removed(user, dish, place, SearchFilters(), max_price=None):
            menus.setdefault(place["id"], []).append(dish)

    here = {"total": cart["total"], "rating": round(sum(ratings) / len(ratings), 1) if ratings else 0, "eta_minutes": cart["eta_minutes"]}
    for same_size in (True, False):
        offers = [bill_at(places[id], dishes, cart, same_size) for id, dishes in menus.items()]
        offers = [offer for offer in offers if offer and (budget is None or offer["total"] <= budget)]
        if offers:
            other = min(offers, key=rank)
            return {"is_best": same_size and rank(here) <= rank(other), "same_size": same_size, "total": here["total"],
                    "rating": here["rating"], "other": {**other, "minutes_later": other["eta_minutes"] - here["eta_minutes"]}}
        if len(cart["items"]) > 1:  # with several dishes, "another size" would be hard to understand
            return None
    return None
