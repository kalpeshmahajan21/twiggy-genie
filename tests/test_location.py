"""The browser's location: nearest city, distance and time, nearest first. It is optional, rounded, deletable, and never leaves our server."""
import json
import logging

import httpx2
import pytest

from app import catalog, location, users
from app.catalog import distance_km
from app.db import transaction
from tests.conftest import error_code
from tests.test_chat import call, chat, of_type, script  # noqa: F401
from tests.test_wallet import as_demo, demo, demo_chat, reply  # noqa: F401

NEAR = {"lat": 12.97112, "lng": 77.60449}  # in Bengaluru
ROUNDED = {"lat": 12.971, "lng": 77.604}


def share(user, lat=NEAR["lat"], lng=NEAR["lng"]):
    return user.client.put("/api/me/location", json={"lat": lat, "lng": lng}, headers=user.headers)


def row_of(user):
    with transaction() as conn:
        return conn.execute("SELECT * FROM users WHERE id = %s", (user.get("/api/me").json()["id"],)).fetchone()


# ---------- Which city ----------

def test_the_numbers_are_in_one_place():
    assert (location.CITY_KM, location.RINGS, location.DECIMALS, location.TOP_RATED) == (40, (3, 5, 10, 20), 3, 4.0)


@pytest.mark.parametrize("lat, lng, city", [(12.97, 77.59, "Bengaluru"), (18.52, 73.86, "Pune"), (28.6, 77.2, "Delhi"), (19.07, 72.88, "Mumbai"),
                                            (13.08, 80.27, "Chennai"), (17.39, 78.49, "Hyderabad"), (13.25, 77.71, "Bengaluru")])
def test_the_nearest_city_within_40_km(demo, lat, lng, city):
    answer = share(demo, lat, lng)
    assert answer.status_code == 200, answer.text
    assert answer.json()["delivers"] and answer.json()["city"] == city
    me = demo.get("/api/me").json()
    assert me["city"] == city and me["located"] is True


@pytest.mark.parametrize("lat, lng", [(15.3, 74.1), (0, 0), (51.5, -0.1), (13.4, 77.59)])  # Goa, the sea, London, 48 km north of Bengaluru
def test_too_far_away_changes_nothing(demo, lat, lng):
    before = demo.get("/api/me").json()
    answer = share(demo, lat, lng).json()
    assert answer["delivers"] is False and "do not deliver there yet" in answer["message"] and "city" in answer["message"]
    assert demo.get("/api/me").json() == before


@pytest.mark.parametrize("body", [{}, {"lat": 91, "lng": 0}, {"lat": 0, "lng": 181}, {"lat": "x", "lng": 1}, {"lat": None, "lng": None}])
def test_nonsense_is_refused(demo, body):
    assert demo.client.put("/api/me/location", json=body, headers=demo.headers).status_code == 422


def test_it_is_rounded_before_it_is_saved(demo):
    share(demo)
    row = row_of(demo)
    assert (row["lat"], row["lng"]) == (ROUNDED["lat"], ROUNDED["lng"])
    assert distance_km(row["lat"], row["lng"], NEAR["lat"], NEAR["lng"]) < 0.12


# ---------- Deleting it ----------

def test_delete_goes_back_to_the_city_centre(demo):
    before = demo.get("/api/me").json()
    share(demo)
    demo.add("D1053")
    demo.place(demo.preview().json()["confirmation_id"])
    assert demo.client.delete("/api/me/location", headers=demo.headers).status_code == 200
    assert demo.get("/api/me").json() == {**before, "wallet_balance": before["wallet_balance"] - 228}
    with transaction() as conn:
        everything = str(conn.execute("SELECT * FROM users u JOIN orders o ON o.user_id = u.id WHERE u.id = %s", (before["id"],)).fetchall())
    assert str(ROUNDED["lat"]) not in everything and str(ROUNDED["lng"]) not in everything  # also not in old orders


def test_another_city_in_the_profile_ends_the_location_but_saving_the_same_city_keeps_it(demo):
    share(demo)
    assert demo.patch("/api/me", {"city": "Bengaluru", "budget": 900}).json()["located"] is True
    assert row_of(demo)["lat"] == ROUNDED["lat"]
    changed = demo.patch("/api/me", {"city": "Pune"}).json()
    assert changed["located"] is False and changed["city"] == "Pune"


def test_an_eval_user_can_still_reset_to_the_city_centre(make_user):
    user = make_user()
    with transaction() as conn:
        conn.execute("UPDATE users SET lat = 12.9, lng = 77.5 WHERE id = %s", (user.get("/api/me").json()["id"],))
    user.patch("/api/me", {"city": "Bengaluru"})
    assert row_of(user)["lat"] != 12.9  # as before this feature


def test_a_new_location_needs_a_new_bill(demo):
    demo.add("D1053")
    old = demo.preview().json()["confirmation_id"]
    share(demo)
    assert error_code(demo.place(old)) == "cart_changed"


# ---------- Nothing changes without it ----------

def test_eval_users_and_users_without_a_location_see_no_change(make_user, demo):
    user = make_user()
    assert error_code(share(user)) == "no_location"
    for someone in (user, demo):
        hits = someone.search(query="dosa")
        assert [hit["rating"] for hit in hits] == sorted((hit["rating"] for hit in hits), reverse=True)
        assert all(hit["distance_km"] is None for hit in hits)
        assert someone.get("/api/restaurants", query="dosa").json()["within_km"] is None


# ---------- Distance, time and rings ----------

def test_distance_and_time_use_the_location(demo):
    share(demo)
    with transaction() as conn:
        place = conn.execute("SELECT * FROM restaurants WHERE id = 'R043'").fetchone()
    km = distance_km(place["lat"], place["lng"], ROUNDED["lat"], ROUNDED["lng"])
    demo.add("D1053")
    cart = demo.cart()
    assert cart["restaurant"]["distance_km"] == round(km, 1)
    assert cart["restaurant"]["travel_minutes"] == catalog.travel_minutes(km)


@pytest.mark.parametrize("query", ["masala dosa", "gulab jamun", "butter chicken", "pav bhaji", "fried rice", None])
def test_search_takes_the_smallest_ring_with_a_match_nearest_first(demo, query):
    share(demo)
    filters = {"query": query} if query else {}
    result = demo.get("/api/restaurants", **filters).json()
    far = [hit["distance_km"] for hit in result["restaurants"]]
    assert far == sorted(far) and max(far) <= result["within_km"]
    with transaction() as conn:
        places = conn.execute("SELECT DISTINCT r.id, r.lat, r.lng FROM restaurants r JOIN dishes d ON d.restaurant_id = r.id WHERE city = 'Bengaluru' "
                              "AND is_open AND (%s::text IS NULL OR d.name ILIKE '%%' || %s || '%%')", (query, query)).fetchall()
    nearest = min(distance_km(place["lat"], place["lng"], **{"lat2": ROUNDED["lat"], "lng2": ROUNDED["lng"]}) for place in places)
    assert result["within_km"] == next(ring for ring in (3, 5, 10, 20) if nearest <= ring)


def test_nothing_is_offered_from_more_than_20_km_away(demo):
    share(demo, 13.25, 77.71)  # north of the city: some restaurants are farther than 20 km
    result = demo.get("/api/restaurants", query="butter chicken").json()
    assert all(hit["distance_km"] <= 20 for hit in result["restaurants"])
    share(demo, 12.65, 77.45)  # 38 km away: everything is too far
    result = demo.get("/api/restaurants", query="butter chicken").json()
    assert result["restaurants"] == [] and "within 20 km" in result["no_match"]
    assert demo.get("/api/suggestions").json()["dishes"] == []


def test_the_bill_shows_the_distance(demo_chat, script):
    user, say = demo_chat
    share(user)
    script([call("add_to_cart", dish_id="D1053"), call("preview_order")])
    events = say("tasty butter chicken")
    bill = of_type(events, "preview")[0]["preview"]  # the bill is on the screen, and the chat says only the total
    assert bill["restaurant"]["distance_km"] == user.cart()["restaurant"]["distance_km"] is not None


# ---------- Never to a model or a log ----------

def secret_numbers():
    return [str(number) for place in (NEAR, ROUNDED) for number in place.values()]


def test_the_model_sees_the_distance_but_never_the_coordinates(demo_chat, script, caplog):
    user, say = demo_chat
    caplog.set_level(logging.DEBUG)
    share(user)
    seen = script([call("search_restaurants", query="butter chicken")], [call("add_to_cart", dish_id="D1053"), call("preview_order")],
                  [call("track_order")], "On its way.")
    say("order a butter chicken and tell me about it")
    say("yes")
    say("where is it?")
    everything = json.dumps([[step["system"], step["contents"]] for step in seen])
    assert '"km"' in everything and '"within_km"' in everything
    assert not [number for number in secret_numbers() if number in everything]
    assert not [number for number in secret_numbers() if number in caplog.text]


def test_another_ai_assistant_never_gets_the_coordinates(server, demo):
    share(demo)
    demo.add("D1053")
    order = demo.place(demo.preview().json()["confirmation_id"]).json()["order"]
    assert order["map"]["home"] == ROUNDED  # our own website may draw the map
    for tool in ("track_order", "view_cart", "search_restaurants", "preview_order", "cancel_order"):
        args = {"order_id": order["id"]} if tool in ("track_order", "cancel_order") else {}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}}
        answer = httpx2.post(server + "/mcp", json=body, timeout=30, headers={**demo.headers, "Accept": "application/json, text/event-stream"})
        assert answer.status_code == 200, answer.text
        assert not [number for number in secret_numbers() if number in answer.text], tool


# ---------- "What is good nearby?" ----------

@pytest.mark.parametrize("message", ["what's good nearby?", "what is good near me", "aas paas kya accha hai", "आसपास क्या अच्छा है", "best restaurants around me"])
def test_up_to_three_top_rated_places(demo_chat, script, message):
    user, say = demo_chat
    share(user)
    seen = script("I am the model")
    text = reply(say(message))
    lines = [line for line in text.splitlines() if line.startswith("- ")]
    assert seen == [] and 1 <= len(lines) <= 3 and all(" km" in line for line in lines)
    assert "famous" not in text.lower() and "मशहूर" not in text
    assert "top rated" in text.lower() or "टॉप रेटेड" in text


def test_top_rated_places_are_open_near_and_fit_the_user(demo):
    demo.patch("/api/me", {"diet": "jain", "allergens": ["dairy"]})
    share(demo)
    who = users.user_from_token(demo.headers["Authorization"].split(" ")[1])
    places = location.top_rated(who)
    assert places and all(place["rating"] >= 4 and place["is_open"] and place["distance_km"] <= 20 for place in places)
    for place in places:
        assert any(dish["can_order"] for dish in demo.get(f"/api/restaurants/{place['id']}/menu").json()["dishes"])


@pytest.mark.parametrize("message", ["masala dosa near me", "order from Chaat Hub 1 nearby", "is there biryani nearby?"])
def test_a_dish_nearby_goes_to_the_model(demo_chat, script, message):
    user, say = demo_chat
    share(user)
    script("I am the model")
    assert reply(say(message)) == "I am the model"


def test_without_a_location_the_model_answers_as_today(demo_chat, script):
    _, say = demo_chat
    seen = script("I am the model")
    assert reply(say("what's good nearby?")) == "I am the model"
    assert "Use my location" in seen[0]["system"] and "never call a place near" in seen[0]["system"]


def test_the_suggested_dishes_are_nearest_first_with_their_distance(demo, monkeypatch):
    assert all(dish["distance_km"] is None for dish in demo.get("/api/suggestions").json()["dishes"])
    share(demo)
    far = [dish["distance_km"] for dish in demo.get("/api/suggestions").json()["dishes"]]
    assert far and None not in far and far == sorted(far)


def test_another_city_also_ends_the_address_near_the_location(demo):
    share(demo)
    address = demo.get("/api/me").json()["address"]
    assert address == "Near your location, Bengaluru"
    assert demo.patch("/api/me", {"city": "Pune", "address": address}).json()["address"] == "Pune city centre"
