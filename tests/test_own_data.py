"""Questions about the user's own orders and wallet. Our code answers them, in one short sentence."""
import pytest

from app import own_data
from app.db import transaction
from tests.test_chat import DISH, call, chat, of_type, reply, script  # noqa: F401  (chat and script are fixtures)

LANGUAGES = {"English": "en", "Hinglish": "hi-latin", "Hindi in Devanagari script": "hi"}
QUESTIONS = {
    "time": ["How long will it take?", "Kitna time lagega?", "कितना time लगेगा?"],
    "wallet": ["How much is left in my wallet?", "Wallet mein kitna bacha hai?", "Wallet में कितना बचा है?"],
    "last": ["What was my last order?", "Mera last order kya tha?", "मेरा last order क्या था?"],
    "spent": ["How much have I spent?", "Kitna kharch kiya?", "कितना खर्च किया?"],
}
ALL = [(topic, text) for topic, texts in QUESTIONS.items() for text in texts]


@pytest.mark.parametrize("topic, text", ALL)
def test_the_question_is_understood(topic, text):
    assert own_data.topic(text) == topic


@pytest.mark.parametrize("text", [
    "how long does the biryani take?", "pay from my wallet", "add 500 to my wallet", "order my last order again", "cancel my last order",
    "2 masala dosa", "yes", "wallet se pay karo", "mera last order phir se karo", "kitne ka hai?", "I want to spend less than 200",
    "is there something under 30 minutes?", "where is my order?"])
def test_other_messages_go_the_normal_way(text):
    assert own_data.topic(text) is None


@pytest.fixture
def buyer(client, make_user):
    """A demo user with a wallet and one order of 2 dosas."""
    from tests.conftest import User
    user = User.__new__(User)
    token = client.post("/api/auth/demo").json()["token"]
    user.client, user.headers = client, {"Authorization": f"Bearer {token}"}
    return user


def ask(user, text, language):
    return own_data.answer(user.get("/api/me").json(), text, language)


def order_two(user):
    assert user.add(DISH, quantity=2).status_code in (200, 201)
    bill = user.preview().json()
    assert user.place(bill["confirmation_id"]).status_code == 200
    return bill


@pytest.mark.parametrize("number, language", enumerate(LANGUAGES))
def test_every_answer_in_every_language(buyer, number, language):
    for topic in ("time", "last", "spent"):  # nothing was ordered yet
        text = ask(buyer, QUESTIONS[topic][number], language)
        assert text and not any(sign.isdigit() for sign in text)
    before = buyer.get("/api/me").json()["wallet_balance"]
    total = order_two(buyer)["total"]
    order = buyer.track("latest").json()
    time, wallet, last, spent = [ask(buyer, QUESTIONS[topic][number], language) for topic in ("time", "wallet", "last", "spent")]
    assert str(order["minutes_left"]) in time and " km" in time and any(name in time for name in own_data.RIDERS)
    assert f"Rs {before - total:,}" in wallet
    assert "2 x " in last and f"Rs {total:,}" in last and order["restaurant_name"] in last
    assert f"Rs {total:,}" in spent
    assert all(text.count("\n") == 0 and len(text) < 160 for text in (time, wallet, last, spent))


def test_a_cancelled_order_is_not_spent_money(buyer):
    order_two(buyer)
    buyer.cancel(buyer.track("latest").json()["id"])
    assert "Rs" not in ask(buyer, "How much have I spent?", "English")


def test_the_time_question_is_about_the_cart_while_a_new_order_is_made(buyer):
    order_two(buyer)
    buyer.add(DISH)
    assert ask(buyer, "How long will it take?", "English") is None  # the model knows the time of this bill


def test_the_model_is_not_asked_and_an_open_bill_stays_open(chat, script):  # noqa: F811
    user, say = chat()
    seen = script()
    assert reply(say("What was my last order?")) == own_data.WORDS["English"]["no_orders"] and seen == []
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    say("order a tasty dosa")
    events = say("How much have I spent?")
    assert of_type(events, "preview") and reply(events).endswith("?")
    say("yes")
    with transaction() as conn:
        assert conn.execute("SELECT count(*) AS n FROM orders o JOIN users u ON u.id = o.user_id WHERE u.id = %s",
                            (user.get("/api/me").json()["id"],)).fetchone()["n"] == 1
