"""The home page: the best price, the best rated dishes and the best rated restaurants. Every dish passes the checks of the search."""
from app.catalog import RINGS, add_details, cheapest_first, read_city, why_removed
from app.models import SearchFilters

SHOWN = 8  # dishes, and restaurants
DISH_RINGS = (1, *RINGS)  # km. A dish may be closer than the first ring of a search
BEST_PRICE_KM = RINGS[0]


def nearest(user, items, rings):
    """The items in the smallest ring that has any, and that ring. Everything and None without a location."""
    if not user["located"]:
        return items, None
    for ring in rings:
        inside = [item for item in items if item["distance_km"] <= ring]
        if inside:
            return inside, ring
    return [], None


def best_rated(items):
    return sorted(items, key=lambda item: (-item["rating"], item["distance_km"] or 0, item.get("price", 0), item["id"]))


def different(dishes, how_many):
    """The first dishes with different names. The size in brackets does not count."""
    first = {}
    for dish in dishes:
        first.setdefault(dish["name"].split(" (")[0], dish)
    return list(first.values())[:how_many]


def best_price(dishes):
    """The dish with the biggest difference to the next cheapest restaurant, for the same dish in the same size. None if there is none.

    We compare with the next cheapest one, not with the dearest. So "best price" is true, and the difference is not made bigger."""
    menus = {}  # name with the size -> restaurant -> its cheapest dish
    for dish in dishes:
        places = menus.setdefault(dish["name"], {})
        places[dish["restaurant_id"]] = min(dish, places.get(dish["restaurant_id"], dish), key=cheapest_first)
    found = []
    for places in menus.values():
        offers = sorted(places.values(), key=cheapest_first)
        if len(offers) > 1 and offers[0]["price"] < offers[1]["price"]:
            found.append({**offers[0], "saving": offers[1]["price"] - offers[0]["price"], "other_id": offers[1]["restaurant_id"]})
    return max(found, key=lambda dish: (dish["saving"], dish["rating"], dish["id"]), default=None)


def card(dish, restaurants):
    return {**dish, "dish_id": dish["id"], "restaurant": restaurants[dish["restaurant_id"]]["name"]}


def read(user):
    restaurants, rows = read_city(user)
    dishes = []
    for row in rows:
        place = restaurants[row["restaurant_id"]]
        dish = {**add_details(row, place), "distance_km": place["distance_km"]}
        if not why_removed(user, dish, place, SearchFilters(), user["budget"]):
            dishes.append(dish)
    dishes = best_rated(dishes)

    near, dishes_km = nearest(user, dishes, DISH_RINGS)
    best = best_price([dish for dish in dishes if not user["located"] or dish["distance_km"] <= BEST_PRICE_KM])
    if best:
        best = {**card(best, restaurants), "other_restaurant": restaurants[best["other_id"]]["name"]}

    menus = {}  # only restaurants that have something for this user
    for dish in dishes:
        menus.setdefault(dish["restaurant_id"], []).append(dish)
    places, places_km = nearest(user, [restaurants[id] for id in menus], RINGS)
    places = [{**place, "photo_dishes": [dish["name"] for dish in different(menus[place["id"]], 2)]} for place in best_rated(places)[:SHOWN]]
    return {"city": user["city"], "located": user["located"], "best_price": best,
            "dishes": [card(dish, restaurants) for dish in different(near, SHOWN)], "dishes_within_km": dishes_km,
            "restaurants": places, "restaurants_within_km": places_km}
