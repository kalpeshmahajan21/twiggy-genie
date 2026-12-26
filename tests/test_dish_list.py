"""The list of dishes on the screen, the dish that Genie names, and a tap on a dish."""
import json

import httpx2
import pytest

from app import dish_list
from app.db import transaction
from tests.test_chat import call, chat, last_result, of_type, reply, script, tool_ends  # noqa: F401


def quantities(user):
    return {item["dish_id"]: item["quantity"] for item in user.cart()["items"]}


def the_list(events):
    return of_type(events, "dishes")[-1]


def menu_dish(dish_id):
    with transaction() as conn:
        return conn.execute("SELECT d.*, r.name AS restaurant, r.city, r.is_open FROM dishes d JOIN restaurants r "
                            "ON r.id = d.restaurant_id WHERE d.id = %s", (dish_id,)).fetchone()


@pytest.fixture
def tap(server):
    """tap(user, dish_id) presses a dish on the screen."""
    def press(user, dish_id, message="this one"):
        response = httpx2.post(server + "/api/chat", json={"message": message, "dish_id": dish_id}, headers=user.headers, timeout=90)
        assert response.status_code == 200, response.text
        return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    return press


# ---------- The list ----------

def test_dosa_finds_every_kind_in_every_restaurant(chat, script):
    seen = script([call("search_restaurants", query="dosa")], "Here they are")
    found = the_list(chat(city="Pune")[1]("which dosas are there?"))
    assert found["title"] == "Dosa in Pune" and found["sort"] == "top" and found["budget"] is None
    assert len(found["dishes"]) == 14 and len({dish["restaurant"] for dish in found["dishes"]}) == 2
    ratings = [dish["rating"] for dish in found["dishes"]]
    assert ratings[3:] == sorted(ratings[3:], reverse=True) and ratings[0] == max(ratings)  # the best rated, the cheapest and the fastest come first
    assert found["dishes"][1]["price"] == min(dish["price"] for dish in found["dishes"]) and found["pick"] == found["dishes"][0]["dish_id"]
    first = found["dishes"][0]
    assert (first["name"], first["price"], first["restaurant"], first["rating"]) == ("Masala Dosa (Special)", 286, "Tadka Junction 29", 4.8)
    assert first["restaurant_rating"] and first["eta_minutes"] and first["distance_km"] is None and first["veg_type"] == "veg"
    options = last_result(seen[1]["contents"], "search_restaurants")["options"]
    assert options[0]["dish_id"] == found["pick"] and options[0]["pick"] is True and len(options) <= 10
    assert not any(option.get("pick") for option in options[1:])


def test_a_complete_dish_name_shows_only_that_dish(chat, script):
    script([call("search_restaurants", query="masala dosa")], "Here")
    names = {dish["name"].split(" (")[0] for dish in the_list(chat(city="Pune")[1]("masala dosa"))["dishes"]}
    assert names == {"Masala Dosa"}


@pytest.mark.parametrize("message", ["dosa under 280", "250 के अंदर dosa"])
def test_with_a_budget_the_best_rated_inside_it_comes_first(chat, script, message):
    script([call("search_restaurants", query="dosa")], "Here")
    found = the_list(chat(city="Pune")[1](message))
    pick = found["dishes"][0]
    assert found["budget"] in (280, 250) and pick["dish_id"] == found["pick"] and pick["price"] <= found["budget"]
    inside = [dish for dish in found["dishes"] if dish["price"] <= found["budget"]]
    assert pick["rating"] == max(dish["rating"] for dish in inside)
    assert len(found["dishes"]) == 14  # the button can also show the others


@pytest.mark.parametrize("message", ["cheapest dosa", "sabse sasta dosa", "सबसे सस्ता डोसा", "सस्ती dosa"])
def test_the_cheapest_first_if_the_user_wants_that(chat, script, message):
    script([call("search_restaurants", query="dosa")], "Here")
    found = the_list(chat(city="Pune")[1](message))
    assert found["sort"] == "price" and found["dishes"][0]["price"] == 228 and found["pick"] == found["dishes"][0]["dish_id"]


@pytest.mark.parametrize("message", ["low rating वाला dosa", "lowest rated dosa", "कम रेटिंग वाला डोसा"])
def test_low_rated_first(chat, script, message):
    script([call("search_restaurants", query="dosa")], "Here")
    found = the_list(chat(city="Pune")[1](message))
    assert found["sort"] == "low" and found["dishes"][0]["rating"] == 3.0


def test_nothing_inside_the_budget_means_no_pick(chat, script):
    seen = script([call("search_restaurants", query="dosa")], "Nothing")
    found = the_list(chat(city="Pune")[1]("tasty dosa under 100"))
    assert found["pick"] is None and found["dishes"]
    assert last_result(seen[1]["contents"], "search_restaurants")["options"] == []


@pytest.mark.parametrize("profile", [{"allergens": ["dairy"]}, {"diet": "jain"}, {"diet": "veg", "allergens": ["gluten", "peanut"]}])
def test_every_dish_in_the_list_passes_the_checks_of_an_order(chat, script, profile):
    script([call("search_restaurants")], "Here")
    user, say = chat(city="Pune", **profile)
    found = the_list(say("show me everything"))["dishes"]
    assert 0 < len(found) <= 30
    for dish in found[::4]:
        assert menu_dish(dish["dish_id"])["is_open"]
        assert user.post("/api/cart/items", json={"dish_id": dish["dish_id"], "replace_cart": True}).status_code == 200


def test_a_menu_is_also_a_list(chat, script):
    script([call("get_menu", restaurant_id="R001")], "Here")
    found = the_list(chat(allergens=["dairy"])[1]("show me the menu"))
    assert found["dishes"] and found["title"] == found["dishes"][0]["restaurant"] and found["pick"]
    assert not any("dairy" in (menu_dish(dish["dish_id"])["allergens"] or []) for dish in found["dishes"])


def test_the_order_words():
    assert dish_list.sort_of("top rated dosa") == dish_list.sort_of("dosa") == "top"
    assert dish_list.sort_of("lowest price") == dish_list.sort_of("कम दाम में") == "price"


# ---------- A tap on a dish ----------

def test_a_tap_adds_exactly_this_dish_without_a_model(chat, script, tap):
    seen = script()
    user, _ = chat(city="Pune")
    dish = next(d for d in dish_list.search({**dict(city="Pune", diet="none", allergens=[], budget=None, located=False, lat=0, lng=0)}, {"query": "mysore masala dosa"}, "")[0]["dishes"]
                if d["price"] == 343)  # there are four with this name in this restaurant, with different prices
    events = tap(user, dish["dish_id"], f"{dish['name']} from {dish['restaurant']}")
    assert reply(events) == "Total ₹343. Shall I place the order?" and quantities(user) == {dish["dish_id"]: 1} and seen == []


def test_a_tap_keeps_the_quantity(chat, script, tap):
    script([call("search_restaurants", query="masala dosa")], "Tadka Junction 29 is the best. Shall I order it?")
    user, say = chat(city="Pune")
    dish = the_list(say("मेरे लिए दो मसाला डोसा"))["dishes"][1]
    tap(user, dish["dish_id"], f"{dish['name']} from {dish['restaurant']}")
    assert quantities(user) == {dish["dish_id"]: 2}


def test_a_tap_on_another_one_of_the_list_takes_its_place(chat, script, tap):
    script([call("search_restaurants", query="masala dosa")], "Which one?")
    user, say = chat(city="Pune")
    dishes = the_list(say("two masala dosa"))["dishes"]
    for dish in dishes[:3]:
        tap(user, dish["dish_id"], f"{dish['name']} from {dish['restaurant']}")
        assert quantities(user) == {dish["dish_id"]: 2}


def test_a_tap_on_another_food_starts_with_one(chat, script, tap, find_dish):
    script()
    user, _ = chat(city="Pune")
    mine, other = find_dish("d.name ~ '^Masala Dosa'", city="Pune"), find_dish("d.name ~ '^Vada Pav'", city="Pune")
    user.post("/api/cart/items", json={"dish_id": mine["id"], "quantity": 3})
    tap(user, other["id"], other["name"])
    assert quantities(user)[other["id"]] == 1


def test_a_tap_cannot_skip_the_allergy_check(chat, script, tap, find_dish):
    script("This has dairy, so I cannot add it.")
    user, _ = chat(allergens=["dairy"])
    bad = find_dish("'dairy' = ANY(d.allergens)")
    events = tap(user, bad["id"], bad["name"])
    assert ("add_to_cart", False) in tool_ends(events) and user.cart()["items"] == [] and not of_type(events, "preview")


def test_an_unknown_dish_id_is_refused(chat, script, tap):
    script("Sorry?")
    user, _ = chat()
    assert not of_type(tap(user, "D9999999"), "preview") and user.cart()["items"] == []


# ---------- The better deal is on the screen ----------

def test_the_better_deal_is_on_the_bill_and_not_in_the_chat(chat, script):
    from tests.test_deals import EXPENSIVE
    seen = script([call("add_to_cart", dish_id=EXPENSIVE)], [call("preview_order")], "Yes", [call("preview_order")])
    _, say = chat()
    events = say("gulab jamun from Green Cafe 103")
    deal = of_type(events, "preview")[0]["preview"]["deal"]
    assert deal["other"]["restaurant"] == "Desi Cafe 55" and reply(events).startswith("Total ₹")
    say("is there a better deal?")
    assert last_result(seen[2]["contents"], "preview_order")["better_deal"]["restaurant"] == "Desi Cafe 55"
