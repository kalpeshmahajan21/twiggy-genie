"""A dish without a number, and several fit: Genie asks which one. Our code asks and understands the answer, without the AI."""
import pytest

from app import choices
from tests.test_catalog import search_all
from tests.test_chat import call, chat, of_type, quantities, reply, script, tool_ends  # noqa: F401

# In Pune: 6 Mysore Masala Dosas from Rs 228 to Rs 343. The best rated is Rs 272 (4.4), the cheapest is Rs 228.
ASK = "I want a Mysore masala dosa"
BEST, CHEAPEST = ("Tiffin Cafe 71", 272), ("Tadka Junction 29", 228)


@pytest.fixture
def pune(chat, script):
    asked = script()
    user, say = chat(city="Pune", diet="veg")
    return user, say, asked


def bill(events):
    """(restaurant, total without extras, how many) of the bill in these events, or None."""
    previews = of_type(events, "preview")
    if not previews:
        return None
    item, = previews[-1]["preview"]["items"]
    return previews[-1]["preview"]["restaurant"]["name"], item["line_total"] // item["quantity"], item["quantity"]


# ---------- The question ----------

@pytest.mark.parametrize("text", [ASK, "mysore masala dosa", "No, actually Mysore masala dosa", "No, I want actually Mysore Mysore masala dosa.",
                                  "Hey, can you order a Mysore masala dosa for me?", "मुझे मैसूर मसाला डोसा चाहिए", "ek mysore masala dosa order kar do",
                                  "हे कैन यू ऑर्डर ए मैसूर मसाला डोसा फॉर मी"])
def test_several_fit_so_nothing_is_added_and_we_ask(pune, text):
    user, say, asked = pune
    events = say(text)
    assert asked == [] and quantities(user) == {} and bill(events) is None
    assert len(of_type(events, "dishes")[-1]["dishes"]) == 6
    for part in ("6", "₹228", "₹343", "₹272", "Tiffin Cafe 71", "Tadka Junction 29"):
        assert part in reply(events)
    assert reply(events).count("?") == 1


def test_the_question_in_english(pune):
    text = reply(pune[1](ASK))
    assert text.startswith("I found 6, from ₹228 to ₹343. Best rated") and "is ₹272 from Tiffin Cafe 71, " in text and "minutes. Cheapest" in text
    assert text.endswith("Which one?")


def test_the_same_dish_is_named_once():
    one = {"dish_id": "A", "name": "Idli", "price": 90, "rating": 4.8, "eta_minutes": 20, "restaurant": "Cafe 1", "km": 2.0}
    other = {**one, "dish_id": "B", "price": 120, "rating": 4.0, "eta_minutes": 30}
    text, _ = choices.said(choices.question([one, other], "English"))
    assert text == "I found 2, from ₹90 to ₹120. Best rated, cheapest and fastest is ₹90 from Cafe 1, 20 minutes. Which one?"
    assert choices.spoken([one, other]) == [one]


# ---------- The answer ----------

@pytest.mark.parametrize("answer, place", [
    ("the 272 one", BEST), ("272 wala", BEST), ("272 वाला", BEST), ("the second one", CHEAPEST), ("दूसरा वाला", CHEAPEST), ("dusra wala", CHEAPEST),
    ("first one", BEST), ("पहला", BEST), ("cheapest", CHEAPEST), ("the cheapest one please", CHEAPEST), ("sabse sasta wala", CHEAPEST), ("सबसे सस्ता", CHEAPEST),
    ("best rated", BEST), ("सबसे अच्छा वाला", BEST), ("Tiffin Cafe wala", BEST), ("टिफिन कैफे वाला", BEST), ("from Tiffin Cafe 71", BEST),
    ("you choose", BEST), ("tum hi choose kar lo", BEST), ("आप ही चुन लो", BEST), ("koi bhi", BEST), ("yes", BEST), ("हाँ", BEST), ("yes, you choose", BEST)])
def test_the_answer_makes_a_bill_and_never_an_order(pune, answer, place):
    user, say, asked = pune
    say(ASK)
    events = say(answer)
    assert bill(events) == (*place, 1) and asked == [], reply(events)
    assert of_type(events, "preview") and "place_order" not in dict(tool_ends(events))
    assert user.get("/api/orders/latest").status_code == 404  # the bill still needs its own yes
    say("yes")
    assert user.get("/api/orders/latest").json()["restaurant_name"] == place[0]


def test_the_fastest_one(pune):
    _, say, asked = pune
    shown = of_type(say(ASK), "dishes")[-1]["dishes"]
    assert of_type(say("fastest"), "preview")[0]["preview"]["eta_minutes"] == min(dish["eta_minutes"] for dish in shown) and asked == []


def test_a_tap_makes_the_bill(chat, script, server):
    import httpx2
    script()
    user, say = chat(city="Pune", diet="veg")
    dish = of_type(say(ASK), "dishes")[-1]["dishes"][3]
    httpx2.post(server + "/api/chat", json={"message": "this one", "dish_id": dish["dish_id"]}, headers=user.headers, timeout=60)
    assert quantities(user) == {dish["name"].split(" (")[0]: 1}


def test_the_same_price_twice_is_asked_again(pune):
    user, say, asked = pune
    say("masala dosa")  # three of them cost Rs 272, all from Tiffin Cafe 71
    again = say("the 272 one")
    assert bill(again) is None and quantities(user) == {} and "4.7" in reply(again) and "4.1" in reply(again) and reply(again).endswith("Which one?")
    events = say("the 4.1 one")
    assert bill(events) == ("Tiffin Cafe 71", 272, 1) and asked == []
    assert of_type(events, "preview")[0]["preview"]["items"][0]["name"] == "Masala Dosa (Large)"


def test_a_yes_over_her_question_is_asked_again(pune, server):
    import httpx2
    user, say, _ = pune
    say(ASK)
    text = httpx2.post(server + "/api/chat", json={"message": "yes", "interrupted_at": 0.4}, headers=user.headers, timeout=60).text
    assert "Which one?" in text and quantities(user) == {}


def test_a_yes_after_an_old_bill_and_a_new_question_orders_nothing(pune):
    user, say, _ = pune
    say("2 masala dosa")  # a bill waits
    say(ASK)
    events = say("yes")
    assert bill(events)[:2] == BEST and user.get("/api/orders/latest").status_code == 404


def test_no_actually_replaces_the_dish_of_the_same_restaurant(pune):
    user, say, _ = pune
    say("masala dosa")
    first = say("tiffin cafe wala")
    assert bill(first)[0] == "Tiffin Cafe 71"
    say("No, actually Mysore masala dosa")
    assert bill(say("best rated"))[:2] == BEST and len(quantities(user)) == 1


def test_a_no_adds_nothing(pune):
    user, say, asked = pune
    say(ASK)
    say("no")
    assert quantities(user) == {} and asked == []


def test_an_unknown_word_goes_to_the_model(pune):
    _, say, asked = pune
    say(ASK)
    say("the crunchy one my sister likes")
    assert len(asked) == 1


# ---------- No question ----------

@pytest.mark.parametrize("text, place, count", [("2 mysore masala dosa", BEST, 2), ("mysore masala dosa for two", BEST, 2), ("best mysore masala dosa", BEST, 1),
                                                ("cheapest mysore masala dosa", CHEAPEST, 1), ("you choose a mysore masala dosa", BEST, 1),
                                                ("सबसे सस्ता मैसूर मसाला डोसा", CHEAPEST, 1), ("can you order 3 mysore masala dosa for me?", BEST, 3)])
def test_straight_to_the_bill(pune, text, place, count):
    _, say, asked = pune
    assert bill(say(text)) == (*place, count) and asked == []


def test_only_one_match_goes_to_the_bill(pune):
    _, say, asked = pune
    events = say("mysore masala dosa under 250")
    assert bill(events) == (*CHEAPEST, 1) and asked == []


def test_the_model_cannot_choose_for_the_user_either(chat, script):
    script([call("search_restaurants", query="mysore masala dosa")], "I add it.")
    user, say = chat(city="Pune", diet="veg")
    events = say("my sister wants a crispy mysore masala dosa")
    assert reply(events).endswith("Which one?") and quantities(user) == {}


def test_a_vague_wish_is_still_answered_by_the_model(chat, script):
    asked = script("What are you in the mood for?")
    _, say = chat(city="Pune", diet="veg")
    assert reply(say("something nice")) == "What are you in the mood for?" and len(asked) == 1


# ---------- Diet and allergies ----------

def test_every_choice_passes_the_diet_and_allergy_checks(chat, script, make_user):
    script()
    user, say = chat(city="Pune", diet="veg", allergens=["dairy"])
    events = say("paneer")
    shown = of_type(events, "dishes")
    for dish in shown[-1]["dishes"] if shown else []:
        assert user.post("/api/cart/items", json={"dish_id": dish["dish_id"], "quantity": 1, "replace_cart": True}).status_code == 200


def test_a_choice_that_became_unsafe_is_not_added(pune):
    user, say, _ = pune
    shown = of_type(say(ASK), "dishes")[-1]["dishes"]
    assert shown
    assert user.patch("/api/me", {"allergens": ["dairy", "gluten", "peanut", "soy", "egg", "tree_nut", "shellfish"]}).status_code == 200
    say("the 272 one")
    left = {item["dish_id"] for item in user.cart()["items"]}
    safe = {dish["id"] for place in search_all(user, query="mysore masala dosa")["restaurants"] for dish in place["matching_dishes"]}
    assert left <= safe


# ---------- A new budget ----------

def test_a_new_budget_for_the_same_dish(pune):
    _, say, asked = pune
    say("Hey, can you order a dosa for me?")
    events = say("So, can you do under 250?")
    dishes = [dish for dish in of_type(events, "dishes")[-1]["dishes"] if dish["price"] <= 250]
    assert asked == []
    assert bill(events) or (str(len(dishes)) in reply(events) and reply(events).endswith("Which one?"))


def test_a_new_budget_after_a_bill(pune):
    _, say, asked = pune
    say(ASK)
    say("best rated")
    assert bill(say("So, can you do under 250?")) == (*CHEAPEST, 1) and asked == []


def test_a_new_budget_that_is_too_low_says_the_lowest_price(pune):
    user, say, asked = pune
    say(ASK)
    assert "Rs 228" in reply(say("can you do under 100?")) and asked == []


# ---------- Budget, place and time in the answer ----------

def test_with_a_budget_we_say_how_many_restaurants_km_and_minutes(pune):
    text = reply(pune[1]("Can you order me a dosa under 280?"))
    assert "dishes from " in text and " restaurants, from ₹" in text and " km, " in text and text.endswith("Which one?")


def test_one_match_with_a_budget_says_the_facts_and_makes_the_bill(pune):
    text = reply(pune[1]("Can you order me a mysore masala dosa under 250?"))
    assert "₹228 from Tadka Junction 29" in text and " km, " in text and " minutes" in text and text.endswith("?") and text.count("?") == 1


HEARD = ["हे कैन यू ऑर्डर ए मसाला डोसा का में", "नो आई वांट एक्चुअली मैसूर मैसूर मसाला डोसा", "सो कैन यू दो अंदर 250"]


def test_the_live_sentences_as_the_browser_heard_them_need_no_ai(chat, script):
    """The browser writes English in Hindi letters. "do under 250" became "दो अंदर 250", which can also mean "two inside"."""
    asked = script("the model answers", "the model answers", "the model answers")
    user, say = chat(city="Pune")
    for message in HEARD:
        reply(say(message))
    assert len(asked) == 0
    assert quantities(user) == {"Mysore Masala Dosa": 1} and user.cart()["total"] == 228


@pytest.mark.parametrize("first", ["order me the mysore masala dosa from that nice place", "2 mysore masala dosa"])
def test_the_words_of_a_dish_stay_in_order(chat, script, first):
    """Live it was "Dosa Masala Mysore"."""
    script([call("search_restaurants", query="mysore masala dosa")], "Which one?")
    user, say = chat(city="Pune")
    say(first)
    text = reply(say("under 100"))
    assert "Mysore Masala Dosa" in text and "Dosa Masala" not in text
