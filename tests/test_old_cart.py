"""Dishes from an earlier chat are still in the cart. A clear order must not wait for the AI because of them."""
import pytest

from tests.test_chat import DISH, call, chat, of_type, reply, script  # noqa: F401

PICK = "D2118"  # the Masala Dosa that our code chooses in Bengaluru


@pytest.fixture
def order(chat, script, find_dish):
    """order(condition for the old dish, text) returns (the old dish, the events, how often the model was asked)."""
    def run(condition, text="2 masala dosa order karo"):
        asked = script()
        user, say = chat()
        old = find_dish(f"d.restaurant_id {condition} (SELECT restaurant_id FROM dishes WHERE id = '{PICK}') AND d.name NOT ILIKE '%%dosa%%'")
        assert user.post("/api/cart/items", json={"dish_id": old["id"], "quantity": 1}).status_code == 200
        return old, say(text), asked
    return run


def bill_of(events):
    return {item["dish_id"]: item["quantity"] for item in of_type(events, "preview")[0]["preview"]["items"]}


def test_an_old_cart_of_another_restaurant_is_replaced_and_genie_says_it(order):
    old, events, asked = order("<>")
    assert bill_of(events) == {PICK: 2} and asked == []
    assert reply(events).startswith("Purana cart hata diya: ") and old["name"] in reply(events)


def test_an_old_dish_of_the_same_restaurant_stays_and_genie_says_it(order):
    old, events, asked = order("=", "2 masala dosa")
    assert bill_of(events) == {old["id"]: 1, PICK: 2} and asked == []
    assert reply(events).startswith("Still in your cart from before: 1 x " + old["name"])


def test_in_the_same_chat_the_model_still_decides(chat, script):
    asked = script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "Shall I replace your cart?")
    _, say = chat()
    say("2 tasty dosas")
    say("2 masala dosa")
    assert len(asked) == 3
