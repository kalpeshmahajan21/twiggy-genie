"""Everybody sees km: from their own location, or else from the city centre, where the delivery time also starts.

It is a new field, "km". distance_km stays empty without a location, because the search rings and the 20 km limit use it."""
from tests.test_chat import call, chat, of_type, script  # noqa: F401
from tests.test_location import demo_chat, share  # noqa: F401


def test_without_a_location_every_card_has_km_and_the_list_says_from_where(chat, script):
    script()
    shown = of_type(chat(city="Pune")[1]("masala dosa"), "dishes")[0]
    assert shown["measured_from"] == "Pune city centre" and shown["query"] == "masala dosa"
    assert all(dish["km"] > 0 and dish["distance_km"] is None for dish in shown["dishes"])


def test_with_a_location_the_km_are_from_there(demo_chat, script):
    user, say = demo_chat
    share(user)
    script()
    shown = of_type(say("masala dosa"), "dishes")[0]
    assert shown["measured_from"] is None and all(dish["km"] == dish["distance_km"] for dish in shown["dishes"])


def test_the_menu_of_one_restaurant_has_km_too(chat, script, find_dish):
    place = find_dish("d.id = 'D0001'")["restaurant_id"]
    script([call("get_menu", restaurant_id=place)], "Here it is.")
    shown = of_type(chat()[1]("what does this place have?"), "dishes")[0]
    assert all(dish["km"] > 0 for dish in shown["dishes"])


def test_the_bill_and_the_cart_have_km(chat, script):
    script()
    user, say = chat(city="Pune")
    bill = of_type(say("2 masala dosa"), "preview")[0]["preview"]
    assert bill["restaurant"]["km"] == user.get("/api/cart/screen").json()["restaurant"]["km"] > 0
    assert bill["restaurant"]["distance_km"] is None


def test_the_api_and_the_mcp_tools_did_not_change(make_user):
    found = make_user(city="Pune").get("/api/restaurants", query="masala dosa").json()["restaurants"][0]
    assert "km" not in found and found["distance_km"] is None
