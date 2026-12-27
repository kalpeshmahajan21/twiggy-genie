"""Beside a bill, a message without a wish changes nothing. In a real recording the model swapped the dish after "Order pay kar do"."""
import pytest

from app import own_data
from app.change_words import wants_change
from app.chat_rules import is_clear_yes
from tests.test_chat import call, chat, no_ai, of_type, quantities, reply, script, tool_ends  # noqa: F401
from tests.test_choices import bill, pune  # noqa: F401
from tests.test_live_bugs import billed  # noqa: F401
from tests.test_orders import count_orders

NEW_YES = ["Order pay kar do.", "Order pay कर दो।", "Order पे कर दो", "ऑर्डर पे कर दो", "Order pe kar do", "Haan theek kar do", "Haan, theek kar do.", "Haan ठीक कर दो", "Haan tick kar do", "yes, tick kar do"]
NO_YES = ["Haan do", "Yes, but make it two", "Order pay kar do nahi", "Order pay कर दो नहीं", "theek kar do", "tick kar do", "ठीक कर दो", "Order pay kar do?", "Haan theek kar do?",
          "pay kar do", "Order pe do", "nahi theek kar do", "Haan theek nahi kar do", "order pay kar do masala dosa"]
NO_WISH = ["theek kar do", "Order pay kar do nahi", "Haan do", "hmm", "yahi order kar do", "Order pay card.", "I am waiting", "tell me a story", "pay by phone"]
WISHES = ["add garlic naan", "remove it", "हटाओ", "बदलो", "और एक", "make it two", "2", "cheaper", "something faster", "another one", "the large one",
          "under 200", "within 20 minutes", "from Sweet Corner", "swap it", "kuch aur dikhao", "aur sasta", "Rava Upma", "without onion", "jaldi wala",
          "the second one", "less spicy", "something light", "दूसरा वाला", "bada wala", "the best one", "Actually idli"]


@pytest.mark.parametrize("text", NEW_YES)
def test_clear_yes_from_the_recording(text):
    assert is_clear_yes(text)


@pytest.mark.parametrize("text", NO_YES)
def test_still_no_yes(text):
    assert not is_clear_yes(text)


@pytest.mark.parametrize("text", NO_WISH + NEW_YES)
def test_no_wish_to_change(text):
    assert not wants_change(text, ["Sweet Corner", "Desi Cafe"])


@pytest.mark.parametrize("text", WISHES)
def test_a_wish_to_change(text):
    assert wants_change(text, ["Sweet Corner", "Desi Cafe"])


@pytest.mark.parametrize("text", NO_WISH)
def test_the_model_cannot_change_the_cart_without_a_wish(billed, script, text):  # noqa: F811
    user, say, _ = billed
    script([call("add_to_cart", dish_id="R001-D02", replace_cart=True)], "I swapped it for you!")
    events = say(text)
    assert quantities(user) == {"Mysore Masala Dosa": 1} and count_orders(user) == 0
    assert ("add_to_cart", True) not in tool_ends(events) and "swapped" not in reply(events)
    assert "Shall I place the order?" in reply(events) or "Order kar doon?" in reply(events) or "Order कर दूँ?" in reply(events)
    say("yes")
    assert count_orders(user) == 1  # the same bill, and the same dish


def test_the_model_can_change_the_cart_with_a_wish(billed, script):  # noqa: F811
    user, say, _ = billed
    script([call("add_to_cart", dish_id=user_dish(user), quantity=0, mode="set")], [call("view_cart")], "It is out.")
    say("please remove that from there")
    assert quantities(user) == {}


def user_dish(user):
    return user.get("/api/cart").json()["items"][0]["dish_id"]


@pytest.mark.parametrize("text", NEW_YES)
def test_the_new_yes_orders_the_dish_of_the_bill(billed, text):
    user, say, asked = billed
    events = say(text)
    assert count_orders(user) == 1 and asked == [] and of_type(events, "model") == []


@pytest.mark.parametrize("text", ["करो ना जल्दी, कितना रहा वक्त?", "kitna waqt lagega", "how long will it take?", "कितना time लगेगा?"])
def test_the_time_beside_a_bill_needs_no_model(billed, text):
    user, say, asked = billed
    minutes = user.get("/api/cart").json()["eta_minutes"]
    events = say(text)
    assert own_data.topic(text) == "time" and asked == [] and of_type(events, "model") == []
    assert str(minutes) in reply(events).split("\n")[0] and bill(events) and count_orders(user) == 0
