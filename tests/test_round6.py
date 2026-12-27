"""What broke in the three recordings of the morning of 27 December."""
import pytest

from app import glow, options
from app.chat_rules import is_clear_yes
from app.hearing import without_small_talk
from tests.test_chat import call, chat, no_ai, of_type, quantities, reply, script, tool_ends  # noqa: F401
from tests.test_choices import bill, pune  # noqa: F401
from tests.test_glow import named_words
from tests.test_live_bugs import billed  # noqa: F401
from tests.test_orders import count_orders


# ---------- 1. The dish glows in the answers of the model too ----------

def dish(number, name, price, restaurant):
    return {"dish_id": number, "name": name, "price": price, "restaurant": restaurant}


FOUND = [dish("a", "Gulab Jamun (Large)", 180, "Sweet Corner 85"), dish("b", "Gulab Jamun", 120, "Chaat Hub 1"),
         dish("c", "Fruit Custard", 150, "Sweet Corner 85"), dish("d", "Fried Rice", 200, "Wok House 7")]


def said_about(text, dishes=FOUND):
    return [(one["dish_id"], text[one["from"]:one["to"]]) for one in glow.marks(text, dishes)]


@pytest.mark.parametrize("text, ids", [
    ("Try the Gulab Jamun (Large) today.", ["a"]),
    ("I found Fruit Custard and gulab jamun.", ["c", "a"]),  # nothing else is said, so it is the first card
    ("Gulab Jamun from Chaat Hub 1 is good.", ["b"]),
    ("At Chaat Hub 1 there is Gulab Jamun.", ["b"]),
    ("Gulab Jamun for ₹120, or Gulab Jamun for ₹180.", ["b", "a"]),
    ("Fruit Custard hai, ₹150 mein. Aur Gulab Jamun, ₹120 mein.", ["c", "b"]),
    ("The cheapest is ₹120 from Chaat Hub 1.", ["b"]),
    ("आपके लिए Fruit Custard है। Gulab Jamun भी है।", ["c", "a"]),
])
def test_our_server_finds_the_dishes_in_the_words_of_the_model(text, ids):
    assert [dish_id for dish_id, _ in said_about(text)] == ids


@pytest.mark.parametrize("text", [
    "I found Rasmalai for you.", "Egg Fried Rice is not here.", "Gulab Jamun (Combo) is closed.", "What would you like?",
    "Fruit Custardy things", "Your budget is ₹500.", "",
])
def test_a_name_that_is_not_in_the_results_never_glows(text):
    assert said_about(text) == []


def test_the_letters_go_to_the_end_of_what_is_said_about_the_dish():
    assert said_about("I found Fruit Custard for ₹150 and Gulab Jamun. Which one?") == [("c", "Fruit Custard for ₹150 and "), ("a", "Gulab Jamun")]


def test_the_answer_of_the_model_names_its_dishes_and_the_page_has_their_cards(chat, script):
    script([call("search_restaurants", cuisine="Desserts")], "I found Fruit Custard and Gulab Jamun. Which one?")
    events = chat(city="Pune", diet="veg")[1]("light desserts please, nothing heavy")
    text, shown = of_type(events, "text")[-1], of_type(events, "dishes")[-1]["dishes"]
    names = {one["dish_id"]: one["name"] for one in shown}
    assert [names[dish_id].split(" (")[0] for dish_id, _ in named_words(text)] == ["Fruit Custard", "Gulab Jamun"]


def test_the_model_speaks_about_an_earlier_list_that_is_still_on_the_page(chat, script):
    script([call("search_restaurants", cuisine="Desserts")], "Here they are.", "The Fruit Custard is lighter.")
    user, say = chat(city="Pune", diet="veg")
    say("light desserts please, nothing heavy")
    assert [words for _, words in named_words(of_type(say("which one is lighter for my stomach"), "text")[-1])] == ["Fruit Custard is lighter"]


@pytest.mark.parametrize("second", [{"query": "lassi"}, {"cuisine": "Chinese"}])
def test_a_dish_of_the_first_search_glows_after_a_second_search_and_has_its_card(chat, script, second):
    script([call("search_restaurants", cuisine="Desserts")], [call("search_restaurants", **second)], "I have Fruit Custard for you.")
    events = chat(city="Pune", diet="veg")[1]("something light and maybe a cold drink")
    (dish_id, _), = named_words(of_type(events, "text")[-1])
    cards = {one["dish_id"]: one["name"] for one in of_type(events, "dishes")[-1]["dishes"]}
    assert cards[dish_id].startswith("Fruit Custard")


# ---------- 1. More sentences for our own code ----------

@pytest.mark.parametrize("message, cuisine", [
    ("Mujhe kuch Chinese khane ka man kar raha hai.", "Chinese"), ("मुझे Chinese खाने का मन है", "Chinese"),
    ("मेरा कुछ चाइनीज खाने का मन कर रहा है", "Chinese"), ("क्या हम थोड़ा सा dessert में कुछ order कर सकते हैं?", "Desserts"),
    ("Actually I I want to eat uh something uh sweet.", "Desserts"), ("um, something sweet", "Desserts"), ("कुछ मीठा खाना है", "Desserts"),
    ("kuch meetha chahiye", "Desserts"),
    ("something sweet and spicy", None), ("Sweet Corner", None), ("mera Chinese khane ka man nahi hai", None), ("मुझे मीठा नहीं खाना", None),
])
def test_more_ways_to_ask_for_a_cuisine(message, cuisine):
    assert options.cuisine_of(without_small_talk(message)) == cuisine


@pytest.mark.parametrize("message, plain", [
    ("Actually I I want to eat uh something uh sweet.", "Actually I want to eat something sweet."),
    ("do do dosa", "do do dosa"), ("2 2 dosa", "2 2 dosa"), ("order the the biryani", "order the biryani"),
    ("एक काम करो, उसकी जगह मुझे एक fruit custard order कर दो", "instead मुझे एक fruit custard order कर दो"),
    ("instead of biryani give me noodles", "instead of biryani give me noodles"), ("yes", "yes"), ("uh", "uh"),
])
def test_small_talk_is_taken_out_and_nothing_else(message, plain):
    assert without_small_talk(message) == plain


@pytest.mark.parametrize("message", ["Mujhe kuch Chinese khane ka man kar raha hai.", "Actually I I want to eat uh something uh sweet.",
                                     "Genie, क्या हम थोड़ा सा dessert में कुछ order कर सकते हैं?"])
def test_these_sentences_glow_without_the_model(pune, message):
    events = pune[1](message)
    assert pune[2] == [] and of_type(events, "text")[-1]["named"]


# ---------- 2. The page follows the talk ----------

@pytest.mark.parametrize("message, name", [
    ("एक काम करो, उसकी जगह मुझे एक fruit custard order कर दो", "Fruit Custard"),
    ("I think the fruit custard will be great", "Fruit Custard"), ("Chilli Paneer करो, large वाला", "Chilli Paneer (Large)"),
])
def test_one_dish_beside_a_list_needs_no_model_and_is_what_the_page_shows(pune, message, name):
    user, say, asked = pune
    say("I want a dessert")
    events = say(message)
    assert asked == [] and count_orders(user) == 0
    shown = of_type(events, "dishes")[-1]["dishes"]
    assert shown and all(one["name"].startswith(name) for one in shown)
    assert bill(events) or of_type(events, "text")[-1]["named"][0]["dish_id"] == shown[0]["dish_id"]


# ---------- 3. "The best one" of the list on the screen ----------

ASK_BEST, ORDER_BEST = "मुझे सबसे अच्छा वाला बताओ", "जो सबसे अच्छा वाला है ना, वो order कर दो, जिसकी rating भी अच्छी हो"


@pytest.fixture(params=["our list", "the list of the model"])
def listed(request, chat, script):
    """Desserts are on the screen."""
    ours = request.param == "our list"
    asked = script(*([] if ours else [[call("search_restaurants", cuisine="Desserts")], "Here are some."]))
    user, say = chat(city="Pune", diet="veg")
    events = say("I want a dessert" if ours else "light desserts please, nothing heavy")
    best = min(of_type(events, "dishes")[-1]["dishes"], key=lambda one: (-one["rating"], one["price"], one["eta_minutes"]))
    asked.clear()
    return user, say, asked, best


def test_tell_me_the_best_one_asks_and_a_yes_makes_the_bill(listed):
    user, say, asked, best = listed
    events = say(ASK_BEST)
    assert asked == [] and quantities(user) == {} and bill(events) is None
    assert best["name"] in reply(events) and best["restaurant"] in reply(events) and reply(events).count("?") == 1
    assert of_type(events, "text")[-1]["named"][0]["dish_id"] == best["dish_id"]
    assert bill(say("yes"))[1] == best["price"] and count_orders(user) == 0 and asked == []


def test_order_the_best_one_makes_the_bill_and_never_an_order(listed):
    user, say, asked, best = listed
    events = say(ORDER_BEST)
    assert asked == [] and quantities(user) == {best["name"].split(" (")[0]: 1} and count_orders(user) == 0
    assert bill(events)[:2] == (best["restaurant"], best["price"])


# ---------- 4. What is a yes ----------

@pytest.mark.parametrize("text", ["Yes, place the order right now.", "Yes, right now", "yes immediately", "place it now", "haan, right away"])
def test_right_now_at_the_end_of_a_clear_yes(text):
    assert is_clear_yes(text)


@pytest.mark.parametrize("text", ["right now", "immediately", "not right now", "Yes, but not right now", "yes, but later", "place the right order", "no, right now",
                                  "right now is it open", "swap it", "change it", "बदल दो", "yes, swap it"])
def test_this_is_still_no_clear_yes(text):
    assert not is_clear_yes(text)


@pytest.mark.parametrize("words", ["Swap it", "yes, swap it.", "change it", "बदल दो", "हाँ, बदल दो"])
def test_swap_it_is_the_yes_to_swap_the_cart(chat, script, find_dish, words):
    old, new = "Mysore Masala Dosa", "Fruit Custard"
    user, say = chat(city="Pune", diet="veg")
    script()
    say("best mysore masala dosa")
    place = user.get("/api/cart").json()["restaurant"]["id"]
    other = find_dish(f"d.name = '{new}' AND r.id <> '{place}'", city="Pune")
    asked = script([call("add_to_cart", dish_id=other["id"], quantity=2, mode="set")], "Your cart has another restaurant. Swap the cart?")
    say("add some light custard for my stomach too")
    asked.clear()
    events = say(words)
    assert asked == [] and quantities(user) == {new: 2} and bill(events) and count_orders(user) == 0


def test_swap_it_beside_a_bill_orders_nothing(billed):
    user, say, asked = billed
    say("swap it")
    assert count_orders(user) == 0 and quantities(user) == {"Mysore Masala Dosa": 1} and asked


# ---------- 5. Only her name ----------

@pytest.mark.parametrize("text", ["Hey Genie.", "Hello Genie", "Hi", "Genie?", "hey jenny", "Hello!", "हेलो जीनी", "Hi there"])
def test_only_a_hello_gets_one_short_question_at_once(pune, text):
    user, say, asked = pune
    events = say(text)
    assert asked == [] and tool_ends(events) == [] and reply(events) in ("Hi! What are you craving?", "Hi! आज क्या खाने का मन है?")


def test_hello_in_the_language_of_the_user(pune):
    say = pune[1]
    say("मुझे Chinese खाना है")
    say("रहने दो")
    assert reply(say("Hey Genie")) == "Hi! आज क्या खाने का मन है?"


def test_hello_beside_a_bill_brings_the_bill_back(billed):
    user, say, asked = billed
    events = say("Hey Genie")
    assert asked == [] and count_orders(user) == 0 and reply(events).endswith("?") and "272" in reply(events)
    say("yes")
    assert count_orders(user) == 1
