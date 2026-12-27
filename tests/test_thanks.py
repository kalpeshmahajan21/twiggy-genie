"""Thanks, bye and small talk are always answered by our code. None of them is ever a yes."""
import pytest

from app import thanks
from app.chat_rules import is_clear_yes
from tests.test_chat import call, chat, no_ai, of_type, quantities, reply, script, tool_ends  # noqa: F401
from tests.test_choices import bill, pune  # noqa: F401
from tests.test_live_bugs import billed  # noqa: F401
from tests.test_orders import count_orders

THANKS = ["Okay, thank you, Jenny.", "Thank YOU Jeannie.", "thank you jini", "धन्यवाद जीनी", "Thank you, Genie", "No, that is all", "No, that's all.", "Nothing else, thank you",
          "Thanks, that's it", "That is all, Genie"]
BYE = ["Good night Genie", "bye genie", "Bye Jenny!"]
SMALL_TALK = ["how is it going", "How's it going, Genie?", "what's up", "What's up Jenny?", "good morning", "Good afternoon, Genie!", "Genie, good evening", "hey genie good morning"]
CAN_YOU = ["Can you order for me?", "can you order for me", "Genie, can you please order for me?", "Could you order something for me?"]


def is_quick(events, asked):
    """No model, no tool, and no "one second", which the browser says only after the event "model"."""
    return asked == [] and tool_ends(events) == [] and of_type(events, "model") == []


@pytest.mark.parametrize("text", THANKS)
def test_thanks_with_any_spelling_of_her_name(text):
    assert thanks.kind(text) == "thanks"


@pytest.mark.parametrize("text", BYE)
def test_bye_with_any_spelling_of_her_name(text):
    assert thanks.kind(text) == "bye"


@pytest.mark.parametrize("text", ["Thank you, one biryani", "thanks, a masala dosa please", "no thanks", "No", "no, that one", "nothing", "that", "good dosa",
                                  "yes, that is all", "Genie, one more", "is that all?", "what's up with my order", "good morning, two idli"])
def test_a_wish_a_no_and_a_yes_are_no_thanks(text):
    assert thanks.kind(text) is None


@pytest.mark.parametrize("text, answer", [
    ("Thank you, Genie", "Anytime! Call me when you are hungry."), ("Good night Genie", "Anytime! Call me when you are hungry."),
    ("shukriya genie", "Kabhi bhi! Bhookh lage toh mujhe bulaiye."), ("धन्यवाद जीनी", "कभी भी! भूख लगे तो मुझे बुलाइए।")])
def test_thanks_without_an_order(pune, text, answer):
    user, say, asked = pune
    if text.startswith("shukriya"):
        say("mujhe kuch nahi chahiye")
        asked.clear()
    events = say(text)
    assert reply(events) == answer and is_quick(events, asked) and count_orders(user) == 0


@pytest.mark.parametrize("text", THANKS + BYE)
def test_thanks_after_an_order(billed, text):
    user, say, asked = billed
    say("yes")
    events = say(text)
    assert is_quick(events, asked) and "?" not in reply(events) and count_orders(user) == 1
    assert reply(events) in [words[kind] for words in thanks.ANSWERS.values() for kind in ("thanks", "bye")]


def test_thanks_after_a_question_of_genie(pune, monkeypatch):
    user, say, asked = pune
    monkeypatch.setattr(thanks.chat_store, "last_reply", lambda user: "What would you like?")
    assert reply(say("thank you")) == "Anytime! Call me when you are hungry." and asked == []


def test_okay_can_still_mean_yes_to_a_question(monkeypatch):
    monkeypatch.setattr(thanks, "waits_for_an_answer", lambda user: False)
    monkeypatch.setattr(thanks.chat_store, "last_reply", lambda user: "Shall I add it?")
    assert thanks.answer({"id": 1}, "okay", "English") is None


@pytest.mark.parametrize("text", THANKS + BYE)
def test_thanks_beside_a_bill_orders_nothing(billed, text):
    user, say, asked = billed
    events = say(text)
    assert reply(events).startswith(("Nothing is ordered yet.", "अभी कुछ order नहीं हुआ।"))
    assert asked == [] and of_type(events, "model") == [] and count_orders(user) == 0 and quantities(user) == {"Mysore Masala Dosa": 1}
    say("yes")
    assert count_orders(user) == 1  # only the real yes


@pytest.mark.parametrize("text", THANKS + BYE)
def test_thanks_after_which_one_chooses_nothing(pune, text):
    user, say, asked = pune
    say("mysore masala dosa")
    events = say(text)
    assert reply(events).startswith(("Nothing is ordered yet.", "अभी कुछ order नहीं हुआ।")) and reply(events).endswith(("Which one?", "कौन सा चाहिए?"))
    assert is_quick(events, asked) and bill(events) is None and quantities(user) == {} and count_orders(user) == 0


def test_thanks_with_a_dish_is_an_order(pune):
    assert reply(pune[1]("Thank you, a masala dosa")).endswith("Which one?")


@pytest.mark.parametrize("text", SMALL_TALK)
def test_small_talk_needs_no_model(pune, text):
    events = pune[1](text)
    assert is_quick(events, pune[2]) and reply(events).endswith("What are you craving?")


@pytest.mark.parametrize("text", CAN_YOU)
def test_can_you_order_without_a_dish(pune, text):
    events = pune[1](text)
    assert is_quick(events, pune[2]) and reply(events) == "Sure! What would you like?"


@pytest.mark.parametrize("text", ["Can you order for me a mysore masala dosa?", "Genie, can you please order for me mysore masala dosa", "Can you order a mysore masala dosa for me?"])
def test_can_you_order_with_a_dish_is_about_the_dish(pune, text):
    events = pune[1](text)
    assert pune[2] == [] and reply(events).endswith("Which one?")


@pytest.mark.parametrize("text", SMALL_TALK + CAN_YOU + ["can you order it for me", "can you order it for me?"])
def test_small_talk_is_never_a_yes(billed, text):
    user, say, _ = billed
    assert not is_clear_yes(text)
    say(text)
    assert count_orders(user) == 0 and quantities(user) == {"Mysore Masala Dosa": 1}


@pytest.mark.parametrize("text", SMALL_TALK + CAN_YOU)
def test_small_talk_beside_a_bill_brings_the_bill_back(billed, text):
    user, say, asked = billed
    events = say(text)
    assert asked == [] and "272" in reply(events) and reply(events).endswith("?") and of_type(events, "model") == []


@pytest.mark.parametrize("text", ["Can you order for me", "can you order for me?"])
def test_she_waits_because_a_dish_can_follow(text):
    from app.complete import is_complete
    assert not is_complete(text)
