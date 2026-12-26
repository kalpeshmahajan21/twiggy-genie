"""Bugs from two live recordings on 26 December. None of these messages needs the AI."""
import asyncio

import pytest

from app import agent
from tests.test_chat import call, chat, no_ai, of_type, quantities, reply, script, slow_model, tool_ends  # noqa: F401
from tests.test_choices import bill, pune  # noqa: F401


def orders_of(user):
    return user.get("/api/orders/latest").status_code


# ---------- A clear no after a bill ----------

@pytest.fixture
def billed(pune):
    """A bill of Rs 272 for one Mysore Masala Dosa waits for a yes."""
    user, say, asked = pune
    assert bill(say("best mysore masala dosa"))[1] == 272
    return user, say, asked


PLAIN_NO = ["No.", "no thanks", "nope", "नहीं", "nahi", "नो", "ji nahi"]
CANCEL = ["not at all", "cancel it", "Cancel.", "रहने दो", "rehne do", "I don't want it", "No, I do not want it", "नहीं चाहिए", "mujhe nahi chahiye",
          "leave it", "forget it", "कैंसिल कर दो", "no no, cancel the order"]


@pytest.mark.parametrize("no", PLAIN_NO)
def test_a_plain_no_keeps_the_cart_and_asks_what_to_change(billed, no):
    user, say, asked = billed
    events = say(no)
    assert asked == [] and tool_ends(events) == [] and of_type(events, "bill_refused")
    assert quantities(user) == {"Mysore Masala Dosa": 1}
    assert reply(events).count("?") == 1 and "272" not in reply(events)


def test_a_plain_no_in_english(billed):
    assert reply(billed[1]("No.")) == "Okay, I did not order it. What would you like to change?"


def test_a_yes_after_a_no_orders_nothing(billed):
    user, say, _ = billed
    seen = user.preview().json()["confirmation_id"]
    say("no")
    say("yes")
    assert user.place(seen).status_code == 409 and orders_of(user) == 404


def test_the_bill_that_was_refused_cannot_be_used(billed):
    user, say, _ = billed
    say("no")
    with agent.chat_store.transaction() as conn:
        open_bills = conn.execute("SELECT count(*) AS n FROM confirmations c JOIN chats h ON h.user_id = c.user_id WHERE c.used_at IS NULL "
                                  "AND h.id = (SELECT max(chat_id) FROM chat_messages)").fetchone()["n"]
    assert open_bills == 0


@pytest.mark.parametrize("no", CANCEL)
def test_a_strong_no_empties_the_cart(billed, no):
    user, say, asked = billed
    events = say(no)
    assert asked == [] and quantities(user) == {} and of_type(events, "bill_refused")
    assert of_type(events, "cart")[-1]["cart"]["items"] == []
    assert "?" not in reply(events)
    say("yes")
    assert orders_of(user) == 404


def test_a_second_no_empties_the_cart(billed):
    user, say, asked = billed
    say("no")
    assert reply(say("no")) == "Okay, your cart is empty now. Nothing was ordered."
    assert asked == [] and quantities(user) == {}


def test_a_no_with_a_new_wish_is_still_a_change(billed):
    user, say, _ = billed
    say("no, make it two")
    assert quantities(user) != {}
    assert bill(say("no, best mysore masala dosa"))[1] == 272


def test_a_no_without_a_bill_goes_to_the_model(pune):
    user, say, asked = pune
    say("cancel it")
    assert len(asked) == 1  # it can be about an order that is on its way


# ---------- "Hey Genie" is heard as another name ----------

@pytest.mark.parametrize("name", ["Hey Genie, ", "Hey Jenny, ", "Hi Jenny ", "Hygiene, ", "He jeanni. ", "हे जेनी ", "हाय जीनी, ", "Genie, "])
def test_her_misheard_name_does_not_matter(pune, name):
    user, say, asked = pune
    text = reply(say(name + "can you order for me a Mysore masala dosa?"))
    assert asked == [] and text.startswith("I found 6") and text.endswith("Which one?")


def test_only_her_name_at_the_start_is_removed():
    from app.hearing import without_name
    assert without_name("Hey Jenny, 2 dosa") == "2 dosa"
    for text in ("jeera rice", "Hey Genie", "hygienic food", "hey, 2 dosa", "I want a genie"):
        assert without_name(text) == text


# ---------- "Forget about the veg biryani" ----------

@pytest.mark.parametrize("text", ["Forget about the masala dosa. Can you order for me a jeera rice?", "leave the masala dosa, order a jeera rice",
                                  "a jeera rice instead of the masala dosa", "मसाला डोसा छोड़ो, जीरा राइस चाहिए", "masala dosa ki jagah jeera rice chahiye",
                                  "मसाला डोसा की जगह जीरा राइस चाहिए"])
def test_only_the_new_dish_counts(pune, text):
    _, say, asked = pune
    events = say(text)
    assert asked == []
    assert {dish["name"].split(" (")[0] for dish in of_type(events, "dishes")[-1]["dishes"]} == {"Jeera Rice"}


def test_the_new_dish_takes_the_place_of_the_forgotten_one(pune):
    user, say, asked = pune
    say("best mysore masala dosa")
    say("Forget about the Mysore masala dosa. Best jeera rice")
    assert asked == [] and quantities(user) == {"Jeera Rice": 1}


def test_mutton_biryani_after_veg_biryani(chat, script):
    asked = script()
    _, say = chat(city="Hyderabad", diet="nonveg")
    events = say("Forget about the veg biryani. Can you order for me a mutton biryani?")
    assert asked == [] and "Mutton Biryani" in str(of_type(events, "dishes")[-1]["dishes"])
    assert "Veg Dum" not in str(of_type(events, "dishes")[-1]["dishes"])


# ---------- Cuisines ----------

@pytest.mark.parametrize("text", ["I want to eat Chinese food", "chinese food please", "Hey Jenny, show me some Chinese food", "mujhe chinese khana hai",
                                  "चाइनीज खाना चाहिए", "what Chinese food do you have?"])
def test_a_cuisine_lists_its_dishes_without_ai(pune, text):
    user, say, asked = pune
    events = say(text)
    assert asked == [] and quantities(user) == {}
    names = ["Chilli Paneer", "Schezwan Fried Rice", "Veg Hakka Noodles", "Veg Manchurian"]
    kinds = of_type(events, "dishes")[-1]["kinds"]
    assert sorted(kind["name"] for kind in kinds) == names
    assert all(name in reply(events) for name in names)
    assert f"₹{min(kind['price'] for kind in kinds)}" in reply(events) and reply(events).count("?") == 1


def test_the_answer_about_a_cuisine_in_english_and_hindi(pune):
    _, say, _ = pune
    text = reply(say("I want to eat Chinese food"))
    assert text.startswith("I found 4 Chinese dishes: ") and " and " in text and text.endswith("Which one?")
    text = reply(say("चाइनीज खाना चाहिए"))
    assert text.startswith("Chinese में 4 options हैं: ") and " और " in text and text.endswith("से। कौन सा?")


def test_every_dish_shows_its_lowest_price(pune):
    dishes = of_type(pune[1]("chinese food"), "dishes")[-1]
    for kind in dishes["kinds"]:
        same = [dish["price"] for dish in dishes["dishes"] if dish["name"].split(" (")[0] == kind["name"]]
        assert not same or kind["price"] <= min(same)


def test_of_more_than_four_dishes_only_the_best_and_the_cheapest_are_spoken(chat, script):
    asked = script()
    _, say = chat(city="Pune", diet="nonveg")
    events = say("north indian food")
    kinds = of_type(events, "dishes")[-1]["kinds"]
    assert asked == [] and len(kinds) == 8
    best, cheapest = max(kind["rating"] for kind in kinds), min(kind["price"] for kind in kinds)
    assert kinds[0]["rating"] == best and cheapest in (kinds[0]["price"], kinds[1]["price"])  # the first cards are the spoken ones
    assert reply(events).startswith("I found 8 North Indian dishes. ") and reply(events).endswith("Which one?") and f"from ₹{cheapest}." in reply(events)
    assert sum(kind["name"] in reply(events) for kind in kinds) <= 2 and len(reply(events)) < 140


def test_a_dish_of_the_cuisine_opens_its_own_question(pune):
    user, say, asked = pune
    say("chinese food")
    text = reply(say("Veg Manchurian"))
    assert asked == [] and text.startswith("I found ") and text.endswith("Which one?") and quantities(user) == {}


@pytest.mark.parametrize("answer", ["the second one", "Manchurian wala"])
def test_a_place_in_the_list_opens_that_dish(pune, answer):
    user, say, asked = pune
    second = of_type(say("chinese food"), "dishes")[-1]["kinds"][1]["name"]
    events = say(answer)
    name = second if "second" in answer else "Veg Manchurian"
    assert asked == [] and quantities(user) == {} and reply(events).count("?") == 1
    assert {dish["name"].split(" (")[0] for dish in of_type(events, "dishes")[-1]["dishes"]} == {name}


@pytest.mark.parametrize("answer", ["yes", "you choose", "cheapest"])
def test_you_choose_after_a_cuisine_makes_only_a_bill(pune, answer):
    user, say, asked = pune
    lowest = min(kind["price"] for kind in of_type(say("chinese food"), "dishes")[-1]["kinds"])
    made = bill(say(answer))
    assert asked == [] and made and made[2] == 1 and orders_of(user) == 404
    assert answer != "cheapest" or made[1] == lowest


def test_the_dishes_of_a_cuisine_pass_the_diet_and_allergy_checks(chat, script):
    script()
    _, say = chat(city="Pune", diet="veg", allergies=["soy"])
    kinds = of_type(say("chinese food"), "dishes")
    assert not kinds or all(kind["veg_type"] == "veg" for kind in kinds[-1].get("kinds", []))
    script()
    _, say = chat(city="Pune", diet="jain")
    events = say("chinese food")
    assert "Schezwan" not in reply(events) or "jain" in str(of_type(events, "dishes")).lower()


@pytest.mark.parametrize("text", ["light chinese food", "chinese food under 200", "chinese food that arrives in 30 minutes",
                                  "chinese food, I am allergic to soy", "a dessert under 150"])
def test_a_cuisine_with_conditions_goes_to_the_model_as_today(pune, text):
    _, say, asked = pune
    say(text)
    assert len(asked) >= 1


def test_without_a_model_a_cuisine_is_never_called_missing(chat, no_ai):
    no_ai()
    _, say = chat(city="Pune", diet="veg")
    text = reply(say("I am in the mood for tasty Chinese food tonight"))
    assert "No restaurant" not in text and "Schezwan Fried Rice" in text


# ---------- Several dishes in one sentence ----------

SEVERAL = "veg Manchurian, Paneer Chilli और Hakka Noodles जैसे कुछ options?"


def test_several_dishes_are_searched_alone(pune):
    user, say, asked = pune
    events = say(SEVERAL)
    assert asked == [] and quantities(user) == {}
    assert sorted(kind["name"] for kind in of_type(events, "dishes")[-1]["kinds"]) == ["Chilli Paneer", "Veg Hakka Noodles", "Veg Manchurian"]
    for name in ("Chilli Paneer", "Veg Hakka Noodles", "Veg Manchurian"):
        assert name in reply(events)
    assert "Close to" not in str(events) and len(of_type(events, "dishes")) == 1
    assert all(kind["count"] >= kind["places"] >= 1 for kind in of_type(events, "dishes")[-1]["kinds"])


def test_a_dish_that_does_not_exist_here_is_named(pune):
    _, say, asked = pune
    events = say("Show me veg manchurian, hakka noodles or paneer biryani")
    assert asked == [] and "Paneer Biryani" in reply(events)
    assert sorted(kind["name"] for kind in of_type(events, "dishes")[-1]["kinds"]) == ["Veg Hakka Noodles", "Veg Manchurian"]
    assert reply(events).startswith("Sorry, no Paneer Biryani right now.")


def test_an_order_of_two_dishes_goes_to_the_model_as_today(pune):
    _, say, asked = pune
    say("order 2 veg manchurian and 1 hakka noodles")
    assert len(asked) >= 1


def test_without_a_model_several_dishes_are_not_mixed(chat, no_ai):
    no_ai()
    _, say = chat(city="Pune", diet="veg")
    text = reply(say("I want veg manchurian and hakka noodles"))
    assert "Veg Manchurian" in text and "Veg Hakka Noodles" in text and "No restaurant" not in text


# ---------- The model is too slow ----------

def test_a_slow_search_ends_with_the_normal_question(chat, slow_model):
    slow_model([call("search_restaurants", query="mysore masala dosa")])
    user, say = chat(city="Pune", diet="veg")
    events = say("a tasty mysore masala dosa")
    assert of_type(events, "error") == [] and quantities(user) == {}
    assert reply(events).startswith("I found 6") and reply(events).endswith("Which one?")


@pytest.mark.parametrize("message, answer", [("something nice for tonight", "Sorry, that took too long. Please try again."),
                                             ("bhai kuch badhiya khilao", "Sorry, bahut time lag gaya. Phir se try kijiye."),
                                             ("कुछ बढ़िया खिलाओ", "Sorry, बहुत समय लग गया। फिर से कोशिश कीजिए।")])
def test_otherwise_one_short_sentence(chat, slow_model, message, answer):
    slow_model()
    events = chat()[1](message)
    assert reply(events) == answer and of_type(events, "error") == []
