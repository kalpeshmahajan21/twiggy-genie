"""The event "rest" says that no bill and no question is open. Then the voice closes by itself after 15 seconds without a word."""
import pytest

from tests.test_chat import call, chat, no_ai, of_type, reply, script  # noqa: F401
from tests.test_choices import bill, pune  # noqa: F401
from tests.test_live_bugs import billed  # noqa: F401


@pytest.mark.parametrize("text", ["thank you", "Good night Genie", "that's it"])
def test_after_thanks_and_bye(pune, text):
    assert len(of_type(pune[1](text), "rest")) == 1


@pytest.mark.parametrize("text", ["hello", "what's up", "can you order for me?", "mysore masala dosa"])
def test_not_while_she_asks_something(pune, text):
    assert of_type(pune[1](text), "rest") == []


def test_thanks_beside_a_question_or_a_bill_is_no_end(pune):
    say = pune[1]
    say("mysore masala dosa")
    assert of_type(say("thank you"), "rest") == []
    assert bill(say("the best one"))
    assert of_type(say("thank you"), "rest") == []


def test_after_an_order_unless_she_asks_something(billed):
    events = billed[1]("yes")
    assert len(of_type(events, "rest")) == (0 if "?" in reply(events) else 1)


def test_after_an_order_without_a_question(billed, monkeypatch):
    from app import agent
    monkeypatch.setattr(agent.learned, "question", lambda *all: None)
    monkeypatch.setattr(agent.suggestions, "dessert_after", lambda user: None)
    events = billed[1]("yes")
    assert "?" not in reply(events) and len(of_type(events, "rest")) == 1 and events[-1]["type"] == "done"
