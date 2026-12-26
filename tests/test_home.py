"""The home page: real dishes, real prices, true titles, and the same checks as the search."""
import pytest

from app import catalog, home
from app.catalog import distance_km
from app.db import transaction
from tests.test_chat import call, chat, of_type, script  # noqa: F401
from tests.test_location import NEAR, ROUNDED, share
from tests.test_wallet import as_demo, demo, demo_chat  # noqa: F401


def page(user):
    answer = user.get("/api/home")
    assert answer.status_code == 200, answer.text
    return answer.json()


def rows(sql, *values):
    with transaction() as conn:
        return conn.execute(sql, values).fetchall()


def base(name):
    return name.split(" (")[0]


PROFILES = [{}, {"diet": "veg"}, {"diet": "jain"}, {"diet": "eggetarian"}, {"allergens": ["peanut"]}, {"allergens": ["dairy", "gluten"]},
            {"budget": 150}, {"diet": "veg", "budget": 200, "allergens": ["tree_nut"]}]


@pytest.mark.parametrize("located", [False, True])
@pytest.mark.parametrize("profile", PROFILES)
def test_every_dish_passes_the_checks_of_the_search(demo, profile, located):
    demo.patch("/api/me", profile)
    if located:
        share(demo)
    found = page(demo)
    shown = found["dishes"] + ([found["best_price"]] if found["best_price"] else [])
    for dish in shown:
        place = rows("SELECT r.* FROM restaurants r JOIN dishes d ON d.restaurant_id = r.id WHERE d.id = %s", dish["dish_id"])[0]
        menu = {item["id"]: item for item in demo.get(f"/api/restaurants/{place['id']}/menu").json()["dishes"]}
        assert place["is_open"] and place["name"] == dish["restaurant"] and menu[dish["dish_id"]]["can_order"]
        assert dish["price"] <= profile.get("budget", 10**6)
    for place in found["restaurants"]:
        menu = demo.get(f"/api/restaurants/{place['id']}/menu").json()["dishes"]
        possible = {item["name"] for item in menu if item["can_order"]}
        assert place["is_open"] and 1 <= len(place["photo_dishes"]) <= 2 and set(place["photo_dishes"]) <= possible
        assert len({base(name) for name in place["photo_dishes"]}) == len(place["photo_dishes"])


def test_the_best_rated_come_first_and_no_dish_name_comes_twice(demo):
    found = page(demo)
    names = [base(dish["name"]) for dish in found["dishes"]]
    assert len(names) == 8 and len(set(names)) == 8
    for part in ("dishes", "restaurants"):
        ratings = [item["rating"] for item in found[part]]
        assert len(ratings) <= 8 and ratings == sorted(ratings, reverse=True)


def test_without_a_location_there_is_no_distance(demo):
    found = page(demo)
    assert found["city"] == "Bengaluru" and not found["located"]
    assert found["dishes_within_km"] is None and found["restaurants_within_km"] is None
    assert all(item["distance_km"] is None for item in found["dishes"] + found["restaurants"])


@pytest.mark.parametrize("spot", [NEAR, {"lat": 13.0420, "lng": 77.6140}, {"lat": 13.10, "lng": 77.70}])
def test_the_distance_in_the_title_is_the_smallest_that_has_something(demo, spot):
    share(demo, **spot)
    found = page(demo)
    here = {key: round(value, 3) for key, value in spot.items()}
    open_places = rows("SELECT lat, lng FROM restaurants WHERE city = 'Bengaluru' AND is_open")
    nearest = min(distance_km(place["lat"], place["lng"], here["lat"], here["lng"]) for place in open_places)
    assert found["dishes_within_km"] == next(ring for ring in (1, 3, 5, 10, 20) if nearest <= ring)
    assert found["restaurants_within_km"] == next(ring for ring in (3, 5, 10, 20) if nearest <= ring)
    assert all(dish["distance_km"] <= found["dishes_within_km"] for dish in found["dishes"])
    assert all(place["distance_km"] <= found["restaurants_within_km"] for place in found["restaurants"])


def test_nothing_near_is_an_empty_page_not_an_error(demo):
    share(demo, 12.65, 77.45)  # everything is more than 20 km away
    found = page(demo)
    assert found["dishes"] == [] and found["restaurants"] == [] and found["best_price"] is None


@pytest.mark.parametrize("located", [False, True])
def test_the_best_price_is_really_the_lowest_and_the_difference_is_true(demo, located):
    best, spot = page(demo)["best_price"], None
    if located:  # stand at one restaurant after the other, until two places within 3 km have the same dish
        for spot in rows("SELECT round(lat::numeric, 3)::float AS lat, round(lng::numeric, 3)::float AS lng FROM restaurants WHERE city = 'Bengaluru' ORDER BY id"):
            share(demo, **spot)
            best = page(demo)["best_price"]
            if best:
                break
    offers = rows("SELECT d.price, r.name, r.id, r.lat, r.lng FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                  "WHERE r.city = 'Bengaluru' AND r.is_open AND d.name = %s", best["name"])
    if located:
        offers = [o for o in offers if distance_km(o["lat"], o["lng"], spot["lat"], spot["lng"]) <= 3]
    here = min(offer["price"] for offer in offers if offer["name"] == best["restaurant"])
    others = [offer for offer in offers if offer["name"] != best["restaurant"]]
    assert best["price"] == here and best["saving"] > 0
    assert best["saving"] == min(offer["price"] for offer in others) - here
    assert best["other_restaurant"] in {offer["name"] for offer in others if offer["price"] == here + best["saving"]}


def test_no_better_price_means_none():
    dish = {"id": "a", "name": "Dosa", "price": 100, "rating": 4, "eta_minutes": 20, "restaurant_id": "R1"}
    assert home.best_price([dish]) is None
    assert home.best_price([dish, {**dish, "id": "b", "restaurant_id": "R2"}]) is None  # the same price
    assert home.best_price([dish, {**dish, "id": "b", "price": 90}]) is None  # the same restaurant
    assert home.best_price([dish, {**dish, "id": "b", "price": 90, "restaurant_id": "R2", "name": "Dosa (Large)"}]) is None  # another size
    found = home.best_price([dish, {**dish, "id": "b", "price": 90, "restaurant_id": "R2"}])
    assert (found["id"], found["saving"], found["other_id"]) == ("b", 10, "R1")


def test_the_page_never_has_coordinates_and_works_for_eval_users(demo, make_user):
    share(demo)
    text = demo.get("/api/home").text
    assert str(ROUNDED["lat"]) not in text and str(ROUNDED["lng"]) not in text and '"lat"' not in text
    assert page(make_user())["dishes"]


def test_opening_the_page_is_not_a_search(demo):
    count = "SELECT count(*) AS n FROM search_events"
    before = rows(count)[0]["n"]
    page(demo)
    assert rows(count)[0]["n"] == before


# ---------- The dishes of an answer, for the photos in the chat ----------

def test_a_search_sends_its_dishes_to_the_screen(demo_chat, script):
    _, say = demo_chat
    script([call("search_restaurants", query="gulab jamun")], "Here is one.")
    shown = of_type(say("tasty gulab jamun"), "dishes")[0]["dishes"]
    fields = {"dish_id", "name", "veg_type", "rating", "price", "eta_minutes", "restaurant", "restaurant_id", "restaurant_rating", "distance_km", "km"}
    assert shown and all(set(dish) == fields for dish in shown)
    assert all("Gulab Jamun" in dish["name"] for dish in shown)


def test_a_menu_and_the_comfort_dishes_are_sent_too(demo_chat, script):
    _, say = demo_chat
    script([call("get_menu", restaurant_id="R073")], "Here is the menu.")
    assert {dish["restaurant"] for dish in of_type(say("menu of Tadka Cafe 73"), "dishes")[0]["dishes"]} == {"Tadka Cafe 73"}
    assert len(of_type(say("I had a bad day"), "dishes")[0]["dishes"]) == 2


# ---------- A tap on a dish sends "dish from restaurant" ----------

@pytest.mark.parametrize("message", ["Butter Chicken from Grill Co 43", "butter chicken from grill co 43."])
def test_a_tapped_dish_is_found_even_if_the_model_searches_only_the_restaurant(demo_chat, script, message):
    _, say = demo_chat
    script([call("search_restaurants", query="Grill Co 43")], "Here it is.")
    shown = of_type(say(message), "dishes")[0]["dishes"]
    assert shown and {(base(dish["name"]), dish["restaurant"]) for dish in shown} == {("Butter Chicken", "Grill Co 43")}


def test_every_dish_on_the_home_page_is_found_after_a_tap(demo):
    found = page(demo)
    for dish in found["dishes"] + [found["best_price"]]:
        query = catalog.tapped_dish("Bengaluru", f"{dish['name']} from {dish['restaurant']}")
        hits = demo.search(query=query)
        assert dish["dish_id"] in [item["id"] for hit in hits for item in hit["matching_dishes"]]


def test_a_wider_search_and_other_messages_stay_as_the_model_wrote_them(demo_chat, script):
    _, say = demo_chat
    script([call("search_restaurants", query="Rasmalai")], "Rasmalai?")
    assert "Rasmalai" in of_type(say("Butter Chicken from Grill Co 43"), "dishes")[0]["dishes"][0]["name"]
    assert catalog.tapped_dish("Bengaluru", "something from Grill Co 43") is None
    assert catalog.tapped_dish("Mumbai", "Butter Chicken from Grill Co 43") is None
