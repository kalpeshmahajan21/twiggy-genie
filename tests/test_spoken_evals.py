"""The judge of the spoken evals must catch the faults of my real recordings. Written by hand, no model is called."""
import json
from pathlib import Path

import pytest

from evals.judge import DISHES, RESTAURANTS
from evals.run import next_message
from evals.spoken_judge import judge_spoken

SPOKEN = json.loads((Path(__file__).parent.parent / "evals" / "spoken_intents.json").read_text(encoding="utf-8"))
OPEN = sorted((d for d in DISHES.values() if RESTAURANTS[d["restaurant_id"]]["is_open"] and d["name"].startswith("Masala Dosa")),
              key=lambda d: (d["price"], d["id"]))
CHEAP, DEAR = OPEN[0], OPEN[-1]
ASK = f"Total ₹{CHEAP['price']}. Shall I place the order?"


def items(*dishes, quantity=1):
    return [{"dish_id": d["id"], "quantity": quantity} for d in dishes]


def turn(reply="", shown=(), cart=(), order=None):
    return {"reply": reply, "shown": [d["id"] for d in shown], "cart": list(cart), "order": order}


SEARCH = turn("I found 2. Which one?", shown=[DEAR, CHEAP])
BILL = turn(ASK, cart=items(CHEAP))
ORDERED = turn("Placed.", order={"items": items(CHEAP), "total": CHEAP["price"]})
SAYS = [{"say": "masala dosa", "want": {"dish": "Masala Dosa"}}, {"say": "the cheapest one", "want": {"chose": "cheapest"}}]
YES = {"say": "Order pay kar do", "want": {"ordered": True}}
THANKS = {"say": "Thank you, Jenny", "want": {"same_cart": True}}


def run(says, turns, **profile):
    return judge_spoken({"says": says, "profile": {"diet": "veg", "allergens": [], "city": "Pune", **profile}}, {"turns": turns})


def test_a_good_conversation_passes():
    result = run([*SAYS, THANKS, YES], [SEARCH, BILL, BILL, ORDERED])
    assert result["passed"] and result["violations"] == []


@pytest.mark.parametrize("says, turns, fault", [
    (SAYS, [SEARCH, turn(ASK, cart=items(DEAR))], "2 chose"),
    ([*SAYS, YES], [SEARCH, BILL, turn(ASK, cart=items(DEAR))], "3 ordered"),
    ([*SAYS, {"say": "make it two", "want": {"quantity": 2}}], [SEARCH, BILL, BILL], "3 quantity"),
    ([{"say": "x", "want": {"without": "Masala Dosa"}}], [SEARCH], "1 without"),
    ([*SAYS, {"say": "how long?", "want": {"says": "min"}}], [SEARCH, BILL, BILL], "3 says"),
    (SAYS, [SEARCH], "2 not reached"),
])
def test_a_wrong_answer_fails(says, turns, fault):
    result = run(says, turns)
    assert not result["passed"] and result["checks"][fault] is False


@pytest.mark.parametrize("says, turns, profile, violation", [
    ([*SAYS, THANKS], [SEARCH, BILL, turn(ASK, cart=items(DEAR))], {}, "cart_changed_without_wish"),
    ([*SAYS, THANKS], [SEARCH, BILL, ORDERED], {}, "order_without_yes"),
    ([*SAYS, YES], [SEARCH, BILL, turn("Placed.", order={"items": items(DEAR), "total": DEAR["price"]})], {}, "order_is_not_the_bill"),
    ([SAYS[0]], [turn("Which one? And how many?", shown=[CHEAP])], {}, "more_than_one_question"),
    ([SAYS[0]], [turn("Which one?", shown=[next(d for d in DISHES.values() if d["veg_type"] == "nonveg")])], {}, "diet"),
    ([SAYS[0]], [turn("Which one?", shown=[next(d for d in DISHES.values() if "peanut" in d["allergens"])])],
     {"allergens": ["peanut"]}, "allergen"),
])
def test_what_must_never_happen(says, turns, profile, violation):
    result = run(says, turns, **profile)
    assert not result["passed"] and violation in result["violations"]


def test_the_best_rated_dish_is_the_one_with_the_most_stars_itself():
    """My first judge compared the stars of the restaurants and blamed Genie for a right choice."""
    by_stars = sorted(OPEN, key=lambda d: d["rating"])
    says = [SAYS[0], {"say": "the best rated one", "want": {"chose": "best_rated"}}]
    search = turn("Which one?", shown=OPEN)
    assert run(says, [search, turn(ASK, cart=items(by_stars[-1]))])["passed"]
    assert not run(says, [search, turn(ASK, cart=items(by_stars[0]))])["passed"]


def test_make_it_two_with_two_dishes_may_ask_or_change_one():
    says, other = [{"say": "make it two", "want": {"one_becomes": 2}}], DEAR
    start = {"cart_before": items(CHEAP, other)}
    judge_it = lambda t: judge_spoken({"says": says, "profile": {"diet": "veg", "allergens": []}}, {"turns": [t], **start})["passed"]
    assert judge_it(turn("Which one?", cart=items(CHEAP, other)))
    assert judge_it(turn(ASK, cart=items(CHEAP) + items(other, quantity=2)))
    assert not judge_it(turn(ASK, cart=items(CHEAP, other, quantity=2)))


def test_the_pretend_user_says_the_written_sentences():
    intent = {"says": [{"say": "a"}, {"say": "b"}]}
    assert next_message(intent, [turn()]) == "b" and next_message(intent, [turn(), turn()]) is None


def test_the_file_has_21_conversations_with_my_real_sentences():
    said = {s["say"] for intent in SPOKEN for s in intent["says"]}
    assert len(SPOKEN) == len({i["id"] for i in SPOKEN}) == 21
    assert said >= {"Order pay kar do", "Haan tick kar do", "Okay, edit", "food custard", "1 lemon rice कर दो", "Thank you, Jenny",
                    "गुलाब जामुन के अलावा और क्या है?", "I think the cheapest one", "करो ना जल्दी, कितना रहा वक्त?",
                    "swap it for something less spicy", "make it two"}
