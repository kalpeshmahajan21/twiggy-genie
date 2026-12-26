"""What broke in the two recordings of 27 December. None of these messages needs the AI."""
import pytest

from app.chat_rules import is_clear_yes
from tests.test_chat import call, chat, of_type, quantities, reply, script, tool_ends  # noqa: F401
from tests.test_choices import bill, pune  # noqa: F401
from tests.test_live_bugs import billed  # noqa: F401
from tests.test_orders import count_orders


# ---------- "Okay, thank you." after an order ----------

THANKS = ["Okay, thank you.", "thanks", "Thank you so much!", "thank you Genie", "okay", "bye", "okay bye", "शुक्रिया", "धन्यवाद", "shukriya", "थैंक यू", "ठीक है, धन्यवाद"]


@pytest.fixture
def ordered(billed):
    user, say, asked = billed
    say("yes")
    assert count_orders(user) == 1
    return user, say, asked


@pytest.mark.parametrize("text", THANKS)
def test_thanks_after_an_order_gets_one_short_answer_at_once(ordered, text):
    user, say, asked = ordered
    events = say(text)
    assert asked == [] and tool_ends(events) == [] and not of_type(events, "preview")
    assert 0 < len(reply(events)) < 60 and "?" not in reply(events)
    assert count_orders(user) == 1 and quantities(user) == {}
    assert len(reply(say(text))) < 60 and asked == []  # and again


@pytest.mark.parametrize("before, thanks, answer", [
    ("mysore masala dosa", "Okay, thank you.", "You're welcome! Enjoy your meal."), ("mysore masala dosa", "शुक्रिया", "आपका स्वागत है! खाने का मज़ा लीजिए।"),
    ("मैसूर मसाला डोसा चाहिए", "thank you", "आपका स्वागत है! खाने का मज़ा लीजिए।"), ("mujhe mysore masala dosa chahiye", "thanks", "Aapka swagat hai! Khaane ka mazaa lijiye.")])
def test_the_answer_is_in_the_language_of_the_user(pune, before, thanks, answer):
    _, say, _ = pune
    say(before)
    say("272")
    say("ok")
    assert reply(say(thanks)) == answer


@pytest.mark.parametrize("text", ["thank you", "Okay, thank you.", "धन्यवाद", "ओके थैंक यू", "bye"])
def test_thanks_beside_a_bill_is_no_yes(billed, text):
    user, say, asked = billed
    events = say(text)
    assert asked == [] and count_orders(user) == 0 and quantities(user) == {"Mysore Masala Dosa": 1}
    assert "272" not in reply(events) or reply(events).endswith("?")
    assert reply(events).count("?") == 1
    say("yes")
    assert count_orders(user) == 1  # the bill still waits for a real yes


def test_thanks_and_a_real_yes_is_a_yes():
    assert is_clear_yes("yes, thank you") and is_clear_yes("haan, thanks") and is_clear_yes("okay") and not is_clear_yes("okay thanks")


def test_thanks_to_which_one_adds_nothing(pune):
    user, say, asked = pune
    say("mysore masala dosa")
    events = say("okay thank you")
    assert asked == [] and quantities(user) == {} and bill(events) is None and reply(events).endswith("Which one?")


def test_thanks_with_a_wish_is_a_wish(ordered):
    user, say, asked = ordered
    assert reply(say("thanks, a masala dosa please")).endswith("Which one?")


# ---------- "Egg rice" and the main ingredient ----------

def names(events):
    return [dish["name"].split(" (")[0] for dish in of_type(events, "dishes")[-1]["dishes"]]


@pytest.mark.parametrize("text, first", [("egg rice", "Egg Biryani"), ("chicken rice", "Hyderabadi Chicken Biryani"), ("paneer rice", "Paneer Biryani"), ("mutton rice", "Mutton Biryani")])
def test_the_ingredient_of_the_wish_comes_first(chat, script, text, first):
    asked = script()
    _, say = chat(city="Hyderabad", diet="nonveg")
    events = say(text)
    assert asked == [] and first in reply(events)
    shown = names(events)
    word = text.split()[0].title()
    assert word in shown[0] and all(word in name for name in shown[:sum(word in name for name in shown)])


def test_an_eggetarian_gets_egg_and_never_meat(chat, script):
    asked = script()
    _, say = chat(city="Hyderabad", diet="eggetarian")
    events = say("क्या तुम मेरे लिए एक egg rice order कर सकते हो?")
    assert asked == [] and "Egg Biryani" in reply(events)
    assert not any(meat in name for name in names(events) for meat in ("Chicken", "Mutton", "Fish", "Crab", "Prawn"))


@pytest.mark.parametrize("diet, allergens", [("veg", []), ("nonveg", ["egg"])])
def test_the_ingredient_never_beats_the_diet_or_an_allergy(chat, script, diet, allergens):
    script()
    _, say = chat(city="Hyderabad", diet=diet, allergens=allergens)
    events = say("egg rice")
    assert "Egg Biryani" not in reply(events) and "Egg Biryani" not in names(events)


@pytest.mark.parametrize("text", ["कुछ अंडे में मिलेगा?", "kuch ande mein milega?", "अंडे का कुछ दिखाओ", "something with egg?"])
def test_something_with_egg_shows_the_egg_dishes(chat, script, text):
    asked = script()
    _, say = chat(city="Hyderabad", diet="eggetarian")
    events = say(text)
    assert asked == [] and set(names(events)) == {"Egg Biryani"} and reply(events).count("?") == 1


def test_something_with_egg_for_a_vegetarian_tells_the_reason(chat, script):
    asked = script()
    _, say = chat(city="Hyderabad", diet="veg")
    text = reply(say("something with egg?"))
    assert asked == [] and "diet" in text


# ---------- "एक" and small words ----------

@pytest.mark.parametrize("text", ["क्या तुम मेरे लिए एक mysore masala dosa order कर सकते हो?", "अच्छा ठीक है, Mysore Masala Dosa order कर दो", "accha theek hai, ek mysore masala dosa order kar do",
                                  "ठीक है एक मैसूर मसाला डोसा ऑर्डर कर दो", "अच्छा, एक mysore masala dosa"])
def test_small_words_need_no_ai(pune, text):
    user, say, asked = pune
    assert of_type(say(text), "dishes") and asked == []


@pytest.mark.parametrize("text", ["4.4 rating वाला", "4.4 वाला", "4.4 star wala", "the one with 4.4 rating", "4.4 rating वाला order कर दो"])
def test_the_dish_with_this_rating(pune, text):
    user, say, asked = pune
    say("mysore masala dosa")
    assert bill(say(text))[1] == 272 and asked == []


# ---------- Her list is short ----------

def test_she_names_only_the_best_and_the_cheapest(pune):
    text = reply(pune[1]("mysore masala dosa"))
    assert text == "I found 6. Best rated is ₹272 from Tiffin Cafe 71. Cheapest is ₹228 from Tadka Junction 29. Which one?"
