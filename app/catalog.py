"""Search, menus and delivery time."""
import math

from app import why_engine
from app.db import transaction
from app.errors import ServiceError
from app.safety import allergen_reasons, blocked_reasons, diet_reasons, dish_allergens

SPEED_KMPH = 25  # our estimate for a scooter in city traffic
DISHES_PER_RESTAURANT = 3
RINGS = (3, 5, 10, 20)  # km. With a location we search in these steps, and never farther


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
    shown = round(km, 1) if user.get("located") else None  # without a location the distance would be from the city centre
    # "km" is only for the screen. The search never uses it, and the API and the MCP tools do not send it
    return {**restaurant, "travel_minutes": travel_minutes(km), "distance_km": shown, "km": round(km, 1)}


def km_away(user, restaurant_id):
    with transaction() as conn:
        place = conn.execute("SELECT lat, lng FROM restaurants WHERE id = %s", (restaurant_id,)).fetchone()
    return add_travel(user, place)["km"]


def in_reach(restaurant):
    """False only if the user shared a location and this is more than 20 km away."""
    return restaurant["distance_km"] is None or restaurant["distance_km"] <= RINGS[-1]


def nearest_ring(user, found):
    """The restaurants of the smallest ring that has any, and its size. Everything and None without a location."""
    if not user.get("located") or not found:
        return found, None
    ring = next(ring for ring in RINGS if any(place["distance_km"] <= ring for place in found))
    return [place for place in found if place["distance_km"] <= ring], ring


def add_details(dish, restaurant):
    return {**dish, "allergens": dish_allergens(dish),
            "eta_minutes": dish["prep_minutes"] + restaurant["travel_minutes"]}


def matches_text(query, dish, restaurant):
    """True if every word is in the dish, restaurant or cuisine name. "biryanis" also finds "biryani"."""
    text = f"{dish['name']} {restaurant['name']} {restaurant['cuisine']}".lower()
    return all(word in text or word.removesuffix("s") in text for word in query.lower().split())


def name_words(text):
    """The words of a dish name, without a size like "(Large)" and without a plural s."""
    return {word.removesuffix("s") for word in text.split(" (")[0].lower().split()}


def find_dish(dish_id):
    """The name and the restaurant of this dish, or None if there is no such dish."""
    with transaction() as conn:
        return conn.execute("SELECT name, restaurant_id FROM dishes WHERE id = %s", (str(dish_id),)).fetchone()


def dish_name(dish_id):
    dish = find_dish(dish_id)
    return dish and dish["name"]


def cuisine_with(user, foods):
    """The cuisine that has these dishes, or None if there are several: {"gulab", "jamun"} -> "Desserts"."""
    places, dishes = read_city(user)
    cuisines = {places[dish["restaurant_id"]]["cuisine"] for dish in dishes if any(food <= name_words(dish["name"]) for food in foods)}
    return cuisines.pop() if len(cuisines) == 1 else None


def restaurant_names(city):
    with transaction() as conn:
        return [row["name"] for row in conn.execute("SELECT name FROM restaurants WHERE city = %s", (city,))]


def tapped_dish(city, message):
    """The search words for a message that is exactly "dish from restaurant", as the buttons of the website send it. Else None."""
    with transaction() as conn:
        found = conn.execute(
            "SELECT d.name || ' ' || r.name AS words FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
            "WHERE r.city = %s AND lower(d.name || ' from ' || r.name) = %s LIMIT 1", (city, message.strip(" .!?").lower())).fetchone()
    return found and found["words"]


def in_a_name(query, dishes):
    """True if a dish has all these words in its own name. Then "dosa" does not mean every dish of a "Dosa House"."""
    return any(name_words(query) <= name_words(dish["name"]) for dish in dishes)


def named_dish(query, dishes):
    """The words of the complete dish name inside the query, or None.

    "masala dosa" names the Masala Dosa, so a Mysore Masala Dosa is not what the user asked for.
    "dosa" is not a complete name, so it can be both."""
    names = [name_words(dish["name"]) for dish in dishes]
    return max((name for name in names if name <= name_words(query)), key=len, default=None)


# Dishes of the same kind. The dataset does not say which dishes are alike, so I wrote this list by hand.
SAME_KIND = [
    {"biryani", "pulao", "rice", "khichdi"},
    {"dosa", "idli", "uttapam", "upma", "vada"},
    {"noodle", "chowmein", "manchurian", "schezwan"},
    {"curry", "makhani", "korma", "josh", "kadai"},
    {"paratha", "roti", "naan", "kulcha"},
    {"roll", "wrap", "burger", "sandwich", "pav"},
    {"salad", "bowl", "sprout"},
    {"dessert", "cake", "brownie", "jamun", "rasmalai", "custard", "kheer", "halwa", "pastry", "cream", "kulfi", "rasgulla"},
]
INGREDIENTS = {"egg", "chicken", "mutton", "fish", "prawn", "crab", "paneer", "aloo", "dal"}  # what a dish is made of
SAYS_LITTLE = {"masala", "veg", "butter"}  # a Paneer Butter Masala is not like a Masala Dosa


def ingredient_rank(query, name):
    """For sorting. Below 0 if the wish names an ingredient and this dish has it: an Egg Biryani for "egg rice". The closest dish is first."""
    asked = name_words(query or "")
    return -closeness(asked, name) if asked & INGREDIENTS & name_words(name) else 0


def closeness(asked, name):
    """How close a dish is to the words the user asked for: 1 for each word they share, and 1 for the same kind."""
    words = name_words(name)
    return len((asked & words) - SAYS_LITTLE) + any(asked & kind and words & kind for kind in SAME_KIND)


def close_dishes(user, filters, max_price):
    """For a dish that this city does not have: the close dishes that pass every rule, the closest first."""
    asked = name_words(f"{filters.query or ''} {filters.cuisine or ''}")
    if "veg" in asked and "non" not in asked:  # who says "veg biryani" does not want egg rice instead
        filters = filters.model_copy(update={"veg_only": True})
    restaurants, dishes = read_city(user)
    found = []
    for dish in dishes:
        restaurant = restaurants[dish["restaurant_id"]]
        dish = {**add_details(dish, restaurant), "restaurant": restaurant["name"]}
        if closeness(asked, dish["name"]) and not why_removed(user, dish, restaurant, filters, max_price):
            found.append(dish)
    found.sort(key=lambda d: (ingredient_rank(filters.query, d["name"]), -closeness(asked, d["name"]), -d["rating"], d["eta_minutes"], d["id"]))
    different = {}  # the best dish of each name, so we never offer the same dish twice
    for dish in found:
        different.setdefault(dish["name"].split(" (")[0], dish)
    return list(different.values())


def why_removed(user, dish, restaurant, filters, max_price):
    """Return every rule that removes this dish from the results. An empty list means it is a match."""
    rules = {
        "closed": not restaurant["is_open"],
        "diet": bool(diet_reasons(user, dish)) or (filters.veg_only and dish["veg_type"] != "veg"),
        "allergen": bool(allergen_reasons(user, dish)),
        "price": max_price is not None and dish["price"] > max_price,
        "eta": filters.max_eta_minutes is not None and dish["eta_minutes"] > filters.max_eta_minutes,
        "spice": ((filters.min_spice is not None and dish["spice_level"] < filters.min_spice)
                  or (filters.max_spice is not None and dish["spice_level"] > filters.max_spice)),
        "rating": filters.min_rating is not None and restaurant["rating"] < filters.min_rating,
    }
    return [rule for rule, removes_it in rules.items() if removes_it]


def read_city(user, cuisine=None):
    """All restaurants of the user's city, open or not, as {id: restaurant}, and all their dishes. With a location: only up to 20 km away."""
    with transaction() as conn:
        restaurants = conn.execute(
            "SELECT * FROM restaurants WHERE city = %s AND (%s::text IS NULL OR lower(cuisine) = lower(%s))",
            (user["city"], cuisine, cuisine)).fetchall()
        restaurants = [place for r in restaurants if in_reach(place := add_travel(user, r))]
        dishes = conn.execute("SELECT * FROM dishes WHERE restaurant_id = ANY(%s)",
                              ([r["id"] for r in restaurants],)).fetchall()
    return {r["id"]: r for r in restaurants}, dishes


def cheapest_first(dish):
    """The rule for the best deal: the lowest price, then the better rating, then the faster one. See deals.py for a whole bill."""
    return dish["price"], -dish["rating"], dish["eta_minutes"]


def best_of_each(dishes):
    """For every dish name, with its size, that was found more than once: the best deal."""
    same = {}
    for dish in dishes:
        same.setdefault(dish["name"], []).append(dish)
    return {name: min(group, key=cheapest_first) for name, group in same.items() if len(group) > 1}


def best_deals_first(result, places, each):
    """Search results as one list: a few dishes of the first restaurants, with the best deal in front of the same dish elsewhere."""
    best = {dish["name"]: {**dish, "best_deal": True} for dish in result["best_deals"]}
    offers = {}  # by id, so no dish is listed twice
    for place in result["restaurants"][:places]:
        for dish in place["matching_dishes"][:each]:
            deal = best.get(dish["name"])
            if deal:
                offers.setdefault(deal["id"], deal)
            offers.setdefault(dish["id"], {**dish, "restaurant": place["name"], "restaurant_id": place["id"]})
    return list(offers.values())[:places * each]


def search_restaurants(user, filters):
    """Open restaurants in the user's city, best rated first, each with its best safe dishes.

    If nothing is left, "removed" counts how many matching dishes each rule took out."""
    max_price = filters.max_price or user["budget"]  # the request beats the profile
    restaurants, dishes = read_city(user, filters.cuisine)
    hits = {id: {**restaurant, "matching_dishes": []} for id, restaurant in restaurants.items()}
    removed = dict.fromkeys(["matching", "diet", "allergen", "price", "eta", "spice", "closed", "rating"], 0)
    wanted = named_dish(filters.query, dishes) if filters.query else None
    if filters.query and in_a_name(filters.query, dishes):
        dishes = [dish for dish in dishes if name_words(filters.query) <= name_words(dish["name"])]
    similar = []  # good dishes with another name than the user asked for
    too_expensive = []  # prices of dishes that are fine except for the price
    for dish in dishes:
        restaurant = hits[dish["restaurant_id"]]
        if filters.query and not matches_text(filters.query, dish, restaurant):
            continue
        dish = add_details(dish, restaurant)
        reasons = why_removed(user, dish, restaurant, filters, max_price)
        if wanted and name_words(dish["name"]) != wanted:
            if not reasons:
                similar.append({"name": dish["name"], "price": dish["price"]})
            continue
        for reason in ["matching", *reasons]:
            removed[reason] += 1
        if reasons == ["price"]:
            too_expensive.append(dish["price"])
        if not reasons:
            restaurant["matching_dishes"].append(dish)

    found, within_km = nearest_ring(user, [hit for hit in hits.values() if hit["matching_dishes"]])
    best = best_of_each([{**dish, "restaurant": hit["name"]} for hit in found for dish in hit["matching_dishes"]])
    for hit in found:
        hit["matching_dishes"].sort(key=lambda d: (-d["rating"], d["eta_minutes"], d["id"]))
        del hit["matching_dishes"][DISHES_PER_RESTAURANT:]
    found.sort(key=lambda r: (r["distance_km"] or 0, -r["rating"], r["travel_minutes"], r["id"]))  # nearest first with a location
    if not user.get("has_sample_history"):
        why_engine.record(user["city"], bool(found), removed)
    over_limit = None
    if too_expensive and not found:
        over_limit = {"limit": max_price, "cheapest": min(too_expensive)}
    missing = not removed["matching"] and not similar  # the city does not have this at all
    found = found[:filters.limit]
    shown = dict.fromkeys(dish["name"] for hit in found for dish in hit["matching_dishes"])  # each name once
    return {"restaurants": found, "within_km": within_km, "best_deals": [best[name] for name in shown if name in best], "removed": None if found else removed, "over_limit": over_limit,
            "no_match": no_match(user, filters) if missing else None,
            "close_dishes": close_dishes(user, filters, max_price)[:2] if missing else [],
            "similar": None if found else min(similar, key=lambda dish: dish["price"], default=None)}


def no_match(user, filters):
    """The real reason when not one name matches. Without it the model blames the price or the diet."""
    asked = " and ".join(f'"{words}"' for words in (filters.query, filters.cuisine) if words) or "this search"
    where = f"within {RINGS[-1]} km of the user" if user.get("located") else f"in {user['city']}"
    return (f"No restaurant {where} has anything that matches {asked}, at any price. "
            "The reason is not the price, the diet, an allergy or closing time")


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
