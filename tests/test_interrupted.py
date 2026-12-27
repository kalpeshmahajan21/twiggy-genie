"""The user talks over Genie, or orders a dish that is already on the screen. The second kind needs no AI."""
import json

import httpx2
import pytest

from app import shortcuts
from app.db import transaction
from app.quantity import Wish
from tests.test_chat import call, chat, chat_of, of_type, reply, script, tool_ends  # noqa: F401  (chat and script are fixtures)
from tests.test_orders import count_orders

SCREEN = [{"dish_id": "A", "name": "Masala Dosa (Special)", "price": 286, "pick": True}, {"dish_id": "B", "name": "Masala Dosa", "price": 272},
          {"dish_id": "C", "name": "Masala Dosa (Large)", "price": 272}, {"dish_id": "D", "name": "Mysore Masala Dosa", "price": 343},
          {"dish_id": "E", "name": "Rava Dosa", "price": 343}]


# ---------- What our code understands without the AI ----------

@pytest.mark.parametrize("text, dish", [
    ("यही order कर दो", "A"), ("इसे order कर दो", "A"), ("इसे ऑर्डर कर दो।", "A"), ("yahi order kar do", "A"), ("order this one please", "A"),
    ("यही वाला ऑर्डर कर दीजिए", "A"), ("यही दो order कर दो", "A"),
    ("286 वाला", "A"), ("272 वाला", "B"), ("272 wala order kar do", "B"), ("₹272 वाला मसाला डोसा", "B"), ("मुझे 272 रुपये वाला चाहिए", "B"),
    ("343 वाला", None), ("343 वाला रवा डोसा", "E"),  # two different dishes cost 343, so we do not guess
    ("999 वाला", None), ("यही", None), ("यह कैसा है", None), ("क्या यही order कर दूँ?", None), ("यही order कर दो लेकिन बिना प्याज", None),
    ("इसे cancel कर दो", None), ("इसे मत order करो", None), ("order kar do", None), ("yes", None), ("2 masala dosa", None),
])
def test_a_dish_on_the_screen(text, dish):
    assert shortcuts.on_screen(text, SCREEN) == dish


@pytest.mark.parametrize("text, yes", [
    ("no, make it three, and cheaper", True), ("cheaper", True), ("और सस्ता", True), ("नहीं, तीन कर दो और सस्ता वाला", True), ("sabse sasta", True),
    ("नो मेक इट 3 और चीपर", True), ("जो मेक इट थ्री और चीपर", True), ("मेक ए 3 और चीपर", True),  # how Chrome writes the first sentence
    ("cheaper biryani", False), ("make it three", False), ("is there something cheaper?", False), ("cheaper but not spicy", False),
])
def test_the_same_dish_cheaper(text, yes):
    assert shortcuts.wants_cheaper(text) is yes


@pytest.mark.parametrize("text", ["no, make it three, and cheaper", "नो मेक इट 3 और चीपर", "जो मेक इट थ्री और चीपर", "मेक ए 3 और चीपर"])
def test_the_new_number_is_understood(text):
    wish = Wish()
    wish.hear("two masala dosa")
    wish.added("Masala Dosa")
    wish.hear(text)
    assert (wish.quantity_of("Masala Dosa", 2), wish.mode("Masala Dosa")) == (3, "set")


# ---------- In the chat ----------

def over(user, server, message, share):
    response = httpx2.post(server + "/api/chat", json={"message": message, "interrupted_at": share}, headers=user.headers, timeout=90)
    assert response.status_code == 200, response.text
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def bill_of(events):
    return of_type(events, "preview")[-1]["preview"]


def test_a_dish_with_a_number_needs_no_model(chat, script):  # noqa: F811
    user, say = chat(city="Pune")
    seen = script()
    bill = bill_of(say("मेरे लिए एक मसाला डोसा, एक नहीं, दो मसाला डोसा"))
    assert [(item["name"], item["quantity"]) for item in bill["items"]] == [("Masala Dosa (Special)", 2)]  # the best rated one
    assert seen == [] and count_orders(user) == 0


def test_this_one_and_the_price_need_no_model(chat, script):  # noqa: F811
    user, say = chat(city="Pune")
    script([call("search_restaurants", query="masala dosa")], "Masala Dosa (Special), ₹286. Shall I order it?")
    say("tasty masala dosa dikhao")
    seen = script()
    bill = bill_of(say("यही order कर दो"))
    assert (bill["items"][0]["name"], bill["total"]) == ("Masala Dosa (Special)", 286)
    assert reply(say("272 वाला")).endswith("कौन सा चाहिए?")  # three of them cost that
    bill = bill_of(say("4.7 वाला"))
    assert (len(bill["items"]), bill["total"]) == (1, 272)
    assert seen == [] and count_orders(user) == 0


def test_the_shortcut_keeps_the_allergy_rule(chat, script):  # noqa: F811
    user, say = chat(city="Pune")
    script([call("search_restaurants", query="masala dosa")], "Here")
    say("tasty masala dosa dikhao")
    screen = [d for e in of_type(say("no"), "dishes") for d in e["dishes"]]  # nothing new
    assert screen == []
    with transaction() as conn:  # the allergy is new, and the dish is still on the screen
        conn.execute("UPDATE users SET allergens = '{dairy,gluten,nuts,soy,egg,shellfish}' WHERE id = %s", (chat_of(user)["id"],))
    script("Sorry, that is not possible")
    events = say("यही order कर दो")
    assert not of_type(events, "preview") and user.cart()["items"] == []


def test_talking_over_her_changes_the_number_and_the_price(chat, script, server):  # noqa: F811
    user, say = chat(city="Pune")
    seen = script()
    assert bill_of(say("two masala dosa"))["total"] == 2 * 286
    bill = bill_of(over(user, server, "no, make it three, and cheaper", 0.4))
    assert [(item["quantity"], item["line_total"]) for item in bill["items"]] == [(3, 3 * 272)]
    assert seen == [] and count_orders(user) == 0
    say("yes")
    assert count_orders(user) == 1


def test_the_model_knows_how_much_the_user_heard(chat, script, server):  # noqa: F811
    user, say = chat(city="Pune")
    script("One two three four five six seven eight nine ten.")
    say("tell me a story")
    seen = script("Fine")
    over(user, server, "no, something light with paneer", 0.5)
    assert "interrupted" in seen[0]["system"] and "first 5 of its 10 words" in seen[0]["system"]
    assert all(set(part) <= {"text", "functionCall", "functionResponse"} for turn in seen[0]["contents"] for part in turn["parts"])
    seen = script("Fine")
    say("tell me another one")
    assert "interrupted" not in seen[0]["system"]


@pytest.mark.parametrize("text", ["yes", "हाँ, order कर दो"])
def test_a_yes_while_she_speaks_orders_nothing(chat, script, server, text):  # noqa: F811
    user, say = chat(city="Pune")
    script()
    say("2 masala dosa")
    script([call("place_order", confirmation_id="x")], "Hm")
    events = over(user, server, text, 1)
    assert count_orders(user) == 0
    assert bill_of(events)["total"] == 572  # she shows the bill once more
    say("yes")
    assert count_orders(user) == 1


@pytest.mark.parametrize("share", [-1, 2, "half"])
def test_the_share_is_checked(chat, script, server, share):  # noqa: F811
    user, _ = chat()
    response = httpx2.post(server + "/api/chat", json={"message": "hi", "interrupted_at": share}, headers=user.headers)
    assert response.status_code == 422
