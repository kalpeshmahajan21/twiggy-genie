"""The page lets the card of the dish glow that Genie is naming. So the answer says which letters are about which dish."""
from app import choices, options
from app.dish_list import first_cards
from tests.test_chat import call, chat, no_ai, of_type, script  # noqa: F401
from tests.test_choices import pune  # noqa: F401


def named_words(event):
    return [(one["dish_id"], event["text"][one["from"]:one["to"]]) for one in event["named"]]


def test_a_list_of_dishes_names_every_card_in_order(pune):
    events = pune[1]("I want to eat Chinese food")
    text, shown = of_type(events, "text")[-1], of_type(events, "dishes")[-1]["kinds"]
    assert named_words(text) == [(kind["dish_id"], kind["name"]) for kind in shown[:options.NAMED]]


def test_a_long_list_names_the_first_two_cards_in_every_language():
    dishes = [{"dish_id": name, "name": name, "price": price, "restaurant": "Cafe", "restaurant_rating": 4, "rating": rating, "eta_minutes": 30, "km": 2}
              for name, price, rating in [("Poha", 200, 4.9), ("Upma", 150, 4.5), ("Idli", 90, 4.1), ("Vada", 120, 4.4), ("Dosa", 180, 4.6)]]
    groups = options.grouped(dishes)
    for language in options.TEXTS:
        text, named = choices.said(options.question(groups, language, "South Indian"))
        assert [text[one["from"]:one["to"]] for one in named] == ["Poha", "Idli"] == [card["name"] for card in options.cards(groups)[:2]]
        assert "₹90" in text and "5" in text and len(text) < 120
    dishes[0]["price"] = 80  # the best rated one is also the cheapest
    text, named = choices.said(options.question(options.grouped(dishes), "English", "South Indian"))
    assert [one["dish_id"] for one in named] == ["Poha"] and "₹80" in text


def test_which_one_names_best_cheapest_and_fastest(pune):
    events = pune[1]("mysore masala dosa")
    text, dishes = of_type(events, "text")[-1], {dish["dish_id"]: dish for dish in of_type(events, "dishes")[-1]["dishes"]}
    words = named_words(text)
    assert [dish_id for dish_id, _ in words] == [dish["dish_id"] for dish in choices.spoken(list(dishes.values()))]
    for dish_id, part in words:
        assert f"₹{dishes[dish_id]['price']} from {dishes[dish_id]['restaurant']}" in part


def test_the_same_question_again_still_knows_the_dishes(pune):
    _, say, _ = pune
    first = of_type(say("mysore masala dosa"), "text")[-1]
    say("cheapest")
    assert of_type(say("mysore masala dosa"), "text")[-1]["named"] == first["named"]


def test_every_language_and_the_missing_dish_keep_the_letters_right():
    dishes = [{"dish_id": i, "name": name, "price": 100 + 10 * len(i), "restaurant": f"Cafe {i}", "restaurant_rating": 4, "rating": 4, "eta_minutes": 30, "km": 2}
              for i, name in [("A", "Chilli Paneer (Half)"), ("BB", "Veg Manchurian"), ("CCC", "Hakka Noodles")]]
    for language in options.TEXTS:
        parts = options.question(options.grouped(dishes), language, "Chinese", ["sushi"])
        text, named = choices.said(parts)
        assert {text[one["from"]:one["to"]] for one in named} == {"Chilli Paneer", "Veg Manchurian", "Hakka Noodles"} and "Sushi" in text
        text, named = choices.said(choices.same_price_question(dishes, language))
        assert [one["dish_id"] for one in named] == ["A", "BB", "CCC"]
        assert all(f"Cafe {one['dish_id']}" in text[one["from"]:one["to"]] for one in named)


def test_an_answer_about_no_dish_names_none(pune):
    _, say, _ = pune
    say("best mysore masala dosa")
    assert "named" not in of_type(say("no"), "text")[-1]


def test_the_dishes_she_names_are_the_first_cards(pune):
    events = pune[1]("mysore masala dosa")
    text, dishes = of_type(events, "text")[-1], of_type(events, "dishes")[-1]["dishes"]
    named = [dish_id for dish_id, _ in named_words(text)]
    assert [dish["dish_id"] for dish in dishes][:len(named)] == named
    fastest = min(dish["eta_minutes"] for dish in dishes)
    assert fastest in [dish["eta_minutes"] for dish in dishes[:3]]  # it has a tag, so it is near the top too


def test_the_first_one_is_the_first_card_also_when_the_list_is_sorted_by_price():
    dishes = [{"dish_id": i, "name": "Dosa", "price": price, "restaurant": f"Cafe {i}", "rating": rating, "eta_minutes": eta, "km": 2}
              for i, price, rating, eta in [("a", 100, 3, 40), ("b", 120, 4, 20), ("c", 140, 3.5, 30), ("d", 160, 5, 50)]]  # the lowest price first
    _, named = choices.said(choices.question(dishes, "English"))
    assert [one["dish_id"] for one in named] == ["a", "d"]  # said in the order of the cards
    asked = {"dishes": dishes, "spoken": ["a", "d"], "named": named}
    assert [dish["dish_id"] for dish in first_cards(dishes)] == ["a", "d", "b", "c"]
    for word, dish_id in [("the first one", "a"), ("second one", "d"), ("the third one", "b"), ("the fourth one", "c")]:
        found = choices.answer(word, asked)
        assert not found and word == "the fourth one" or found[0]["dish_id"] == dish_id, word
