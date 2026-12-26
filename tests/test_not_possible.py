"""A dish that is not possible now: our code says so, names a close dish, and shows all close dishes at once."""
import pytest

from tests.test_catalog import search_all
from tests.test_chat import call, chat, last_result, no_ai, of_type, quantities, reply, script  # noqa: F401

LANGUAGES = [("2 masala dosa", "Sorry, Masala Dosa is not available right now. Would you like {name} instead?"),
             ("2 masala dosa chahiye", "Sorry, abhi Masala Dosa nahi mil raha. Uski jagah {name} dekhenge?"),
             ("मुझे दो मसाला डोसा चाहिए", "Sorry, अभी Masala Dosa नहीं मिल रहा। उसकी जगह {name} देखेंगे?")]


@pytest.mark.parametrize("order, answer", LANGUAGES)
def test_a_close_dish_is_offered_by_our_code(chat, script, order, answer):
    asked = script()  # the model is not asked
    user, say = chat(city="Delhi", diet="veg")  # Delhi has no dosa of this name
    events = say(order)
    shown = of_type(events, "dishes")[-1]
    pick = next(dish for dish in shown["dishes"] if dish["dish_id"] == shown["pick"])
    assert reply(events) == answer.format(name=pick["name"]) and asked == [] and quantities(user) == {}
    bill = of_type(say("yes"), "preview")[0]["preview"]  # a yes only makes the bill
    assert [(item["dish_id"], item["quantity"]) for item in bill["items"]] == [(shown["pick"], 2)]


def test_all_close_dishes_are_shown_and_each_one_can_be_ordered(chat, script, make_user):
    script()
    user, say = chat(city="Pune", diet="veg", allergens=["dairy"])
    shown = of_type(say("2 biryani"), "dishes")[-1]
    assert shown["title"] == "Close to Biryani" and len(shown["dishes"]) > 2
    for dish in shown["dishes"]:
        assert user.post("/api/cart/items", json={"dish_id": dish["dish_id"], "quantity": 1, "replace_cart": True}).status_code == 200




@pytest.mark.parametrize("order, words", [("2 masala dosa under 50", "The lowest price is Rs {price}"), ("मुझे 50 के अंदर दो मसाला डोसा चाहिए", "सबसे कम Rs {price}")])
def test_over_the_budget_we_say_the_real_lowest_price(chat, script, make_user, order, words):
    script([call("search_restaurants", query="masala dosa")])
    price = search_all(make_user(city="Pune", budget=50), query="masala dosa")["over_limit"]["cheapest"]
    user, say = chat(city="Pune", budget=50)
    text = reply(say(order))
    assert words.format(price=price) in text and "Rs 50" in text and quantities(user) == {}


@pytest.mark.parametrize("order", ["masala dosa", "मसाला डोसा चाहिए"])
def test_without_a_number_the_model_searches_and_our_code_answers(chat, script, order):
    seen = script([call("search_restaurants", query="masala dosa")], "The exact name is not available.")
    _, say = chat(city="Delhi", diet="veg")
    text = reply(say(order))
    assert text.startswith("Sorry") and "Masala Dosa" in text and "exact" not in text and len(seen) == 1


def test_a_longer_wish_is_still_answered_by_the_model(chat, script):
    seen = script([call("search_restaurants", query="masala dosa")], "Delhi has none.")
    _, say = chat(city="Delhi", diet="veg")
    say("masala dosa for my mother, she likes it crispy")
    assert len(seen) == 2


def test_if_the_name_exists_but_nothing_is_possible_the_similar_ones_are_on_the_screen(chat, script, make_user, monkeypatch):
    from app import catalog, dish_list
    real = catalog.why_removed
    def closed(user, dish, restaurant, filters, max_price):
        return ["closed"] if catalog.name_words(dish["name"]) == {"masala", "dosa"} else real(user, dish, restaurant, filters, max_price)
    monkeypatch.setattr(catalog, "why_removed", closed)
    monkeypatch.setattr(dish_list, "why_removed", closed)
    script()
    _, say = chat(city="Pune", diet="veg")
    events = say("दो मसाला डोसा")
    shown = of_type(events, "dishes")[-1]
    assert shown["title"] == "Close to Masala Dosa" and all("Mysore Masala Dosa" in dish["name"] for dish in shown["dishes"])
    assert reply(events).startswith("Sorry, अभी Masala Dosa नहीं मिल रहा। उसकी जगह Mysore Masala Dosa")


def test_the_note_for_the_model_has_our_sentence(chat, script):
    seen = script([call("search_restaurants", query="masala dosa")], "Sorry.")
    chat(city="Delhi", diet="veg")[1]("masala dosa for my mother, she likes it crispy")
    note = last_result(seen[1]["contents"], "search_restaurants")["note"]
    assert "Sorry, Masala Dosa is not available right now. Would you like " in note and "Never say that the exact name" in note
