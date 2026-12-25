"""The user's location from the browser. Optional, rounded to about 100 metres, and deletable.

Only distances leave our server. The coordinates never go to a model, to another assistant or to a log."""
from app.catalog import RINGS, add_details, distance_km, read_city, why_removed
from app.chat_rules import normal
from app.db import transaction
from app.errors import ServiceError
from app.models import SearchFilters
from app.mood import food_in, says

CITY_KM = 40  # the nearest city must be this close
DECIMALS = 3  # of a degree, which is about 100 metres
TOP_RATED = 4.0  # the lowest rating that we call top rated

NEARBY = ["near ?by", "near me", "around me", "around here", "close to me", "close by", "aas ?paas", "pass mein", "paas mein", "paas me", "nazdeek", "nazdik",
          "आसपास", "आस पास", "पास में", "नज़दीक", "नज़दीक में"]
GOOD = ["whats", "what", "good", "best", "top", "nice", "famous", "popular", "recommend", "suggest", "restaurants?", "places?", "kya", "acch?[aie]", "achh?[aie]",
        "क्या", "अच्छा", "अच्छी", "अच्छे", "मशहूर", "बढ़िया", "रेस्टोरेंट"]
WORDS = {
    "English": {"title": "Top rated and open near you:", "line": "- {name}: rated {rating}, {km} km away, {cuisine}", "ask": "Which one would you like?",
                "none": "I found no top rated place within 20 km that is open and fits you. Tell me a dish, and I will look for it."},
    "Hinglish": {"title": "Aapke paas top rated aur khule restaurants:", "line": "- {name}: rating {rating}, {km} km door, {cuisine}", "ask": "Kaunsa chahiye?",
                 "none": "20 km ke andar koi top rated restaurant khula nahi mila jo aapke liye sahi ho. Koi dish bataiye, main dhoondhti hoon."},
    "Hindi in Devanagari script": {"title": "आपके पास टॉप रेटेड और खुले रेस्टोरेंट:", "line": "- {name}: रेटिंग {rating}, {km} km दूर, {cuisine}",
                                   "ask": "कौन सा चाहिए?", "none": "20 km के अंदर कोई टॉप रेटेड रेस्टोरेंट खुला नहीं मिला जो आपके लिए सही हो। कोई डिश बताइए, मैं ढूँढती हूँ।"},
}


# ---------- Share and delete ----------

def share(user, place):
    """Use this location if one of our cities is within 40 km. Otherwise nothing is saved."""
    if user["is_eval"]:
        raise ServiceError("no_location", "Users of /api/eval/token have no location", 403)
    lat, lng = round(place.lat, DECIMALS), round(place.lng, DECIMALS)
    with transaction() as conn:
        cities = conn.execute("SELECT city, avg(lat) AS lat, avg(lng) AS lng FROM restaurants GROUP BY city").fetchall()
        km, city = min((distance_km(city["lat"], city["lng"], lat, lng), city["city"]) for city in cities)
        if km > CITY_KM:
            return {"delivers": False, "city": None, "message": "We do not deliver there yet. Please choose a city in your profile"}
        address = f"Near your location, {city}" if user["address"].endswith("city centre") else user["address"]
        conn.execute("UPDATE users SET lat = %s, lng = %s, city = %s, address = %s, located = TRUE WHERE id = %s", (lat, lng, city, address, user["id"]))
    return {"delivers": True, "city": city, "message": f"You are in or near {city}. We show the nearest restaurants first"}


def clean_orders(conn, user):
    """Old orders keep a copy of the place for the map. Put the city centre there instead."""
    conn.execute("UPDATE orders o SET lat = c.lat, lng = c.lng FROM restaurants r, "
                 "(SELECT city, avg(lat) AS lat, avg(lng) AS lng FROM restaurants GROUP BY city) c "
                 "WHERE r.id = o.restaurant_id AND c.city = r.city AND o.user_id = %s", (user["id"],))


def delete(user):
    """Forget the location, also in old orders. From now on the city centre counts, as before."""
    with transaction() as conn:
        clean_orders(conn, user)
        return conn.execute(
            "UPDATE users u SET lat = c.lat, lng = c.lng, located = FALSE, "
            "address = CASE WHEN address LIKE 'Near your location, %%' THEN u.city || ' city centre' ELSE address END "
            "FROM (SELECT city, avg(lat) AS lat, avg(lng) AS lng FROM restaurants GROUP BY city) c WHERE c.city = u.city AND u.id = %s RETURNING u.*",
            (user["id"],)).fetchone()


# ---------- "What is good nearby?" ----------

def asks_nearby(message):
    return says(normal(message), NEARBY) and says(normal(message), GOOD) and food_in(message) is None


def top_rated(user):
    """Up to 3 open places with a high rating and a dish for this user, from the smallest ring that has 3 of them."""
    restaurants, dishes = read_city(user)
    fitting = {dish["restaurant_id"] for dish in dishes
               if not why_removed(user, add_details(dish, restaurants[dish["restaurant_id"]]), restaurants[dish["restaurant_id"]], SearchFilters(), user["budget"])}
    good = [place for place in restaurants.values() if place["id"] in fitting and place["rating"] >= TOP_RATED]
    good.sort(key=lambda place: (-place["rating"], place["distance_km"]))
    for ring in RINGS:
        inside = [place for place in good if place["distance_km"] <= ring]
        if len(inside) >= 3:
            break
    return inside[:3]


def nearby_text(user, language):
    words, places = WORDS[language], top_rated(user)
    if not places:
        return words["none"]
    lines = [words["line"].format(name=place["name"], rating=place["rating"], km=place["distance_km"], cuisine=place["cuisine"]) for place in places]
    return "\n".join([words["title"], *lines, words["ask"]])


def fact(user, message):
    """One line for the model, without any coordinates. None if there is nothing to say."""
    if user["located"]:
        return ("The user shared their location. Search results are the nearest ones, and km is the distance. Say the km when you offer a dish. "
                "Call a restaurant top rated, never famous")
    if asks_nearby(message) and not user["is_eval"]:
        return "We do not know where the user is, only the city, so never call a place near, nearby or nearest. Offer top rated ones, and say that they can press Use my location to see what is near"
    return None
