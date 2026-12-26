"""When a city does not have a dish at all: say so, and offer up to 2 close dishes that this user can really order."""
import pytest

from tests.test_catalog import search_all
from tests.test_chat import call, chat, last_result, no_ai, of_type, quantities, reply, script  # noqa: F401


def close(user, **filters):
    return search_all(user, **filters)["close_dishes"]


def menu_dish(user, dish):
    """The same dish on the real menu, with the reasons why this user cannot order it."""
    menu = user.get(f"/api/restaurants/{dish['restaurant_id']}/menu").json()
    assert menu["restaurant"]["city"] == user.get("/api/me").json()["city"] and menu["restaurant"]["is_open"]
    assert menu["restaurant"]["name"] == dish["restaurant"]
    return next(d for d in menu["dishes"] if d["id"] == dish["id"])


@pytest.mark.parametrize("query", ["biryani", "biryanis", "chicken biryani", "बिरयानी", "पनीर बिरयानी"])
@pytest.mark.parametrize("profile", [
    {"diet": "veg"}, {"diet": "nonveg"}, {"diet": "jain"}, {"diet": "nonveg", "allergens": ["egg", "soy", "dairy"]}, {"diet": "veg", "budget": 200},
])
def test_close_dishes_are_real_and_pass_every_check(make_user, query, profile):
    user = make_user(city="Pune", **profile)
    dishes = close(user, query=query)
    assert len(dishes) <= 2
    for dish in dishes:
        real = menu_dish(user, dish)
        assert real["can_order"] and (real["name"], real["price"]) == (dish["name"], dish["price"])
        assert dish["price"] <= profile.get("budget", 10_000)


def test_for_biryani_in_pune_we_offer_two_different_rice_dishes(make_user):
    dishes = close(make_user(city="Pune", diet="veg"), query="biryani")
    names = {dish["name"].split(" (")[0] for dish in dishes}
    assert len(names) == 2 and all("Rice" in name for name in names)


@pytest.mark.parametrize("city", ["Bengaluru", "Pune", "Hyderabad"])
@pytest.mark.parametrize("query", ["veg biryani", "Veg Biryanis", "वेज बिरयानी", "veg sushi rice"])
def test_who_says_veg_gets_no_egg_or_meat_instead(make_user, city, query):
    user = make_user(city=city, diet="nonveg")
    assert [dish["name"] for dish in close(user, query=query) if menu_dish(user, dish)["veg_type"] != "veg"] == []


def test_non_veg_is_not_veg(make_user):
    user = make_user(city="Pune", diet="nonveg")
    assert close(user, query="non veg biryani") == close(user, query="biryani")


def test_the_price_in_the_request_counts_too(make_user):
    user = make_user(city="Pune", diet="nonveg", budget=1000)
    assert all(dish["price"] <= 150 for dish in close(user, query="biryani", max_price=150))
    assert close(user, query="biryani", max_price=1) == []


def test_an_allergy_we_cannot_check_gets_no_offer(make_user):
    assert close(make_user(city="Pune", allergens=["sesame"]), query="biryani") == []


def test_a_wish_for_a_cuisine_works_too(make_user):
    assert len(close(make_user(city="Pune", diet="veg"), cuisine="Biryani")) == 2


@pytest.mark.parametrize("query", ["sushi", "Spice Palace 999"])
def test_nothing_is_called_close_if_it_is_not(make_user, query):
    result = search_all(make_user(city="Pune"), query=query)
    assert result["no_match"] and result["close_dishes"] == []


def test_masala_alone_does_not_make_a_dish_close(make_user):
    """A Paneer Butter Masala is not like a Masala Dosa."""
    from app.catalog import closeness
    assert closeness({"masala", "dosa"}, "Paneer Butter Masala (Large)") == 0
    assert closeness({"masala", "dosa"}, "Idli Sambar") > 0


def test_no_offer_when_the_dish_exists_in_the_city(make_user):
    assert close(make_user(city="Mumbai"), query="biryani") == []
    assert close(make_user(city="Pune", diet="veg"), query="butter chicken") == []  # it exists, but not for this user


# ---------- In the chat ----------

ORDERS = [("order 10 tasty biryanis", "has biryani"), ("das tasty biryani chahiye", "biryani nahi hai"), ("मुझे दस टेस्टी बिरयानी चाहिए", "biryani नहीं है")]


def test_the_model_gets_only_the_close_dishes(chat, script):
    seen = script([call("search_restaurants", query="biryani")], "Sorry.")
    chat(city="Pune", diet="veg")[1]("tasty biryani")
    result = last_result(seen[1]["contents"], "search_restaurants")
    assert len(result["options"]) == 2 and all(option["dish_id"] and option["restaurant"] for option in result["options"])
    assert "Pune" in result["note"] and "Do not search again" in result["note"]


@pytest.mark.parametrize("first, second", list(zip([order for order, _ in ORDERS], ["yes, the first one", "haan, pehla wala", "हाँ, पहला वाला"])))
def test_the_close_dish_gets_the_quantity(chat, script, make_user, first, second):
    dish = close(make_user(city="Pune", diet="veg"), query="biryani")[0]
    script([call("search_restaurants", query="biryani")], "Sorry.", [call("add_to_cart", dish_id=dish["id"], quantity=1)], [call("preview_order")])
    user, say = chat(city="Pune", diet="veg")
    say(first)
    assert of_type(say(second), "preview")[0]["preview"]["items"][0]["quantity"] == 10
    assert list(quantities(user).values()) == [10]


@pytest.mark.parametrize("order, reason", ORDERS)
def test_without_ai_the_offer_can_be_copied_and_keeps_the_quantity(chat, no_ai, make_user, order, reason):
    no_ai()
    dishes = close(make_user(city="Pune", diet="veg"), query="biryani")
    user, say = chat(city="Pune", diet="veg")
    text = reply(say(order))
    assert "Pune" in text and reason in text
    lines = [line for line in text.splitlines() if line.startswith("- ")]
    assert len(lines) == 2 and all(dish["name"] in line for dish, line in zip(dishes, lines))
    say(f"{dishes[0]['name']} from {dishes[0]['restaurant']}")
    assert list(quantities(user).values()) == [10]
