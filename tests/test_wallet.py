"""The demo wallet: demo money only, taken inside the order transaction, given back exactly once."""
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from app import orders, users, wallet
from app.chat_rules import bill_text, payment_wish, placed_text
from app.db import transaction
from app.errors import ServiceError
from tests.conftest import error_code
from tests.test_chat import DISH, call, chat, of_type, reply, script, tool_ends  # noqa: F401
from tests.test_orders import count_orders, placed, ready, run_sql, set_price  # noqa: F401

HINGLISH, HINDI = "Hinglish", "Hindi in Devanagari script"


def as_demo(user):
    """The same test user object, but logged in as a new "Try the demo" visitor."""
    user.headers = {"Authorization": f"Bearer {users.create_demo_user(uuid.uuid4().hex)}"}
    return user


@pytest.fixture
def demo(make_user):
    return as_demo(make_user())


@pytest.fixture
def demo_chat(chat):
    user, say = chat()
    return as_demo(user), say


@pytest.fixture
def signed_up(make_user, client):
    form = {"email": f"{uuid.uuid4().hex}@example.com", "password": "a test password", "diet": "nonveg", "city": "Bengaluru", "address": "12 Test Road"}
    user = make_user()
    user.headers = {"Authorization": f"Bearer {client.post('/api/auth/signup', json=form).json()['token']}"}
    return user


def balance(user):
    return user.get("/api/me").json()["wallet_balance"]


def set_balance(user, rupees):
    run_sql("UPDATE users SET wallet_balance = %s WHERE id = %s", rupees, user.get("/api/me").json()["id"])


def bill_for(user, quantity=1, **body):
    user.add(DISH, quantity=quantity)
    return user.preview(**body).json()


def reply(events):
    return "".join(e["text"] for e in of_type(events, "text"))


# ---------- Who has a wallet ----------

def test_a_demo_user_starts_with_2000(demo):
    me = demo.get("/api/me").json()
    assert (me["wallet_limit"], me["wallet_balance"]) == (2000, 2000)


def test_a_new_account_has_no_wallet_until_it_is_turned_on(signed_up):
    me = signed_up.get("/api/me").json()
    assert (me["wallet_limit"], me["wallet_balance"]) == (None, None)
    me = signed_up.patch("/api/me", {"wallet_limit": 750}).json()
    assert (me["wallet_limit"], me["wallet_balance"]) == (750, 750)
    me = signed_up.patch("/api/me", {"wallet_limit": None}).json()
    assert (me["wallet_limit"], me["wallet_balance"]) == (None, None)


def test_saving_the_profile_again_does_not_fill_the_wallet(demo):
    set_balance(demo, 300)
    assert demo.patch("/api/me", {"wallet_limit": 2000, "budget": 500}).json()["wallet_balance"] == 300
    assert demo.patch("/api/me", {"diet": "veg"}).json()["wallet_balance"] == 300


@pytest.mark.parametrize("limit", [0, -5, 100_001, "a lot"])
def test_impossible_limits(signed_up, limit):
    assert signed_up.patch("/api/me", {"wallet_limit": limit}).status_code == 422


def test_add_demo_money_fills_up_to_the_limit(demo):
    set_balance(demo, 120)
    assert demo.post("/api/wallet/fill").json()["wallet_balance"] == 2000
    assert demo.post("/api/wallet/fill").json()["wallet_balance"] == 2000


def test_adding_never_takes_money_away(demo):
    set_balance(demo, 2300)  # possible after a refund
    assert demo.post("/api/wallet/fill").json()["wallet_balance"] == 2300


def test_no_money_without_a_wallet(signed_up):
    assert error_code(signed_up.post("/api/wallet/fill")) == "no_wallet"


# ---------- Users of /api/eval/token: exactly as before ----------

def test_eval_users_have_no_wallet_and_cannot_get_one(make_user):
    user = make_user()
    assert user.get("/api/me").json()["wallet_balance"] is None
    assert error_code(user.patch("/api/me", {"wallet_limit": 500})) == "no_wallet"
    assert error_code(user.post("/api/wallet/fill")) == "no_wallet"


@pytest.mark.parametrize("payment", [None, "cash", "wallet"])
def test_eval_users_order_as_before(ready, set_price, payment):
    set_price(2001)
    user, _ = ready()
    preview = user.preview(**({"payment": payment} if payment else {})).json()
    assert preview["wallet"] is None
    second = user.place(preview["confirmation_id"]).json()
    assert second["status"] == "needs_second_confirmation" and second["wallet"] is None
    done = user.place(second["confirmation_id"]).json()
    assert done["status"] == "placed" and done["message"] == f"Order {done['order']['id']} is placed"
    assert done["order"]["payment"] is None and done["wallet_left"] is None


# ---------- Paying ----------

def test_the_bill_shows_now_and_after(demo):
    preview = bill_for(demo)
    assert preview["wallet"] == {"payment": "wallet", "balance": 2000, "balance_after": 1657, "enough": True, "limit": 2000}
    assert balance(demo) == 2000  # a bill costs nothing


def test_an_order_takes_the_money(demo):
    result = demo.place(bill_for(demo)["confirmation_id"]).json()
    assert result["order"]["payment"] == "wallet" and result["wallet_left"] == 1657 == balance(demo)


def test_cash_on_delivery_takes_nothing(demo):
    preview = bill_for(demo, payment="cash")
    assert preview["wallet"]["payment"] == "cash" and preview["wallet"]["balance_after"] == 2000
    result = demo.place(preview["confirmation_id"]).json()
    assert result["order"]["payment"] == "cash" and balance(demo) == 2000


def test_second_yes_above_2000_stays_and_pays_once(demo):
    demo.patch("/api/me", {"wallet_limit": 5000})
    preview = bill_for(demo, 6)  # Rs 2,058
    second = demo.place(preview["confirmation_id"]).json()
    assert second["status"] == "needs_second_confirmation" and balance(demo) == 5000
    assert second["wallet"]["balance_after"] == 2942
    assert demo.place(second["confirmation_id"]).json()["wallet_left"] == 2942 == balance(demo)


def test_low_balance_is_said_before_the_yes_and_refused_after_it(demo):
    set_balance(demo, 342)
    preview = bill_for(demo)
    assert preview["wallet"]["enough"] is False and preview["wallet"]["balance_after"] is None
    assert error_code(demo.place(preview["confirmation_id"])) == "low_balance"
    assert balance(demo) == 342 and count_orders(demo) == 0
    assert len(demo.cart()["items"]) == 1  # nothing moved, also not the cart


def test_a_balance_of_exactly_the_total_is_enough(demo):
    set_balance(demo, 343)
    assert demo.place(bill_for(demo)["confirmation_id"]).json()["wallet_left"] == 0


def test_balance_dropped_after_the_bill(demo):
    preview = bill_for(demo)
    set_balance(demo, 10)
    assert error_code(demo.place(preview["confirmation_id"])) == "low_balance"
    assert balance(demo) == 10 and count_orders(demo) == 0


def test_wallet_turned_off_after_the_bill(demo):
    preview = bill_for(demo)
    demo.patch("/api/me", {"wallet_limit": None})
    assert error_code(demo.place(preview["confirmation_id"])) == "no_wallet"
    assert count_orders(demo) == 0


def test_no_money_moves_if_the_order_fails(demo, monkeypatch):
    preview = bill_for(demo)

    def broken(*_):
        raise ServiceError("broken", "The database failed at the last moment")
    monkeypatch.setattr(orders, "read_order", broken)  # the very last step of placing
    assert error_code(demo.place(preview["confirmation_id"])) == "broken"
    assert balance(demo) == 2000 and count_orders(demo) == 0


def test_the_database_itself_refuses_less_than_zero(demo):
    with pytest.raises(psycopg.errors.CheckViolation):
        set_balance(demo, -1)


# ---------- At the same time ----------

def test_the_same_yes_six_times_pays_once(demo):
    id = bill_for(demo)["confirmation_id"]
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: demo.place(id), range(6)))
    assert sorted(r.status_code for r in results) == [200] + [409] * 5
    assert balance(demo) == 1657 and count_orders(demo) == 1


def test_a_repeated_yes_later_pays_nothing(demo):
    id = bill_for(demo)["confirmation_id"]
    demo.place(id)
    demo.add(DISH)  # the same cart again
    assert error_code(demo.place(id)) == "confirmation_used"
    assert balance(demo) == 1657


def test_two_orders_at_the_same_time_make_one(demo):
    ids = [bill_for(demo)["confirmation_id"], demo.preview().json()["confirmation_id"]]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(demo.place, ids))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert balance(demo) == 1657 and count_orders(demo) == 1


def test_two_payments_at_the_same_time_cannot_go_below_zero(demo):
    """Even if the lock on the cart were missing, only one of two payments of Rs 1,500 fits in Rs 2,000."""
    user = {"id": demo.get("/api/me").json()["id"]}

    def pay(_):
        try:
            with transaction() as conn:
                return wallet.pay(conn, user, 1500)
        except ServiceError as error:
            return error.code
    with ThreadPoolExecutor(2) as pool:
        assert sorted(map(str, pool.map(pay, range(2)))) == ["500", "low_balance"]
    assert balance(demo) == 500


# ---------- Cancelling ----------

def order_id(user, **body):
    return user.place(bill_for(user, **body)["confirmation_id"]).json()["order"]["id"]


def test_cancelling_twice_returns_the_money_once(demo):
    id = order_id(demo)
    first = demo.cancel(id).json()
    assert first["refunded"] == 343 and balance(demo) == 2000
    assert error_code(demo.cancel(id)) == "already_cancelled"
    assert balance(demo) == 2000


def test_cancelling_six_times_at_once_returns_the_money_once(demo):
    id = order_id(demo)
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: demo.cancel(id), range(6)))
    assert sorted(r.status_code for r in results) == [200] + [409] * 5
    assert balance(demo) == 2000


def test_a_cash_order_returns_nothing(demo):
    assert demo.cancel(order_id(demo, payment="cash")).json()["refunded"] == 0
    assert balance(demo) == 2000


def test_too_late_to_cancel_returns_nothing(demo):
    id = order_id(demo)
    run_sql("UPDATE orders SET placed_at = now() - interval '5 minutes' WHERE id = %s", id)
    assert error_code(demo.cancel(id)) == "too_late_to_cancel"
    assert balance(demo) == 1657


# ---------- The words ----------

BILL = {"restaurant": {"name": "Chaat Hub 1"}, "eta_minutes": 17, "item_total": 272, "delivery_fee": 0, "tax": 0, "total": 272,
        "budget": None, "items": [{"name": "Dosa", "quantity": 1, "line_total": 272}],
        "wallet": {"payment": "wallet", "balance": 2000, "balance_after": 1728, "enough": True, "limit": 2000}}


@pytest.mark.parametrize("language", ["English", HINGLISH, HINDI])
def test_the_chat_says_only_the_total(language):  # the screen shows the charges and both balances
    text = bill_text(BILL, language)
    assert "₹272" in text and text.count("₹") == text.count("?") == 1


@pytest.mark.parametrize("language", ["English", HINGLISH, HINDI])
def test_low_balance_text_does_not_ask_for_a_yes(language):
    low = {**BILL["wallet"], "balance": 120, "balance_after": None, "enough": False}
    text = bill_text({**BILL, "wallet": low}, language)
    assert "Rs 120" in text and "?" not in text and "(yes/no)" not in text
    assert ("कैश" if language == HINDI else "cash on delivery") in text
    too_big = bill_text({**BILL, "wallet": {**low, "limit": 200}}, language)
    assert text != too_big and "200" in too_big  # filling up would not be enough, so we do not offer it


@pytest.mark.parametrize("language", ["English", HINGLISH, HINDI])
def test_placed_text_is_short(language):
    text = placed_text({"total": 272, "eta_minutes": 17, "payment": "wallet"}, language)
    assert "17" in text and "272" not in text


@pytest.mark.parametrize("text, wish", [
    ("cash on delivery", "cash"), ("COD", "cash"), ("I'll pay cash", "cash"), ("cash kar do", "cash"), ("कैश ऑन डिलीवरी", "cash"),
    ("नकद दूंगा", "cash"), ("yes, cash on delivery", "cash"), ("pay from my wallet", "wallet"), ("wallet se pay karo", "wallet"),
    ("वॉलेट से", "wallet"), ("add demo money", "add"), ("demo money add karo", "add"), ("wallet mein paise daalo", "add"),
    ("डेमो मनी जोड़ो", "add"), ("fill my wallet", "add"), ("top up my wallet", "add"), ("wallet recharge kar do", "add"),
    ("no cash", None), ("cash nahi", None), ("कैश नहीं", None), ("cashew chicken", None), ("yes", None), ("add a masala dosa", None),
    ("how much is in my wallet?", None), ("2 dosa", None),
])
def test_payment_wish(text, wish):
    assert payment_wish(text) == wish


# ---------- In the chat ----------

def test_chat_pays_after_a_clear_yes(demo_chat, script):
    user, say = demo_chat
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    events = say("a tasty mysore masala dosa")
    paid = of_type(events, "preview")[0]["preview"]["wallet"]
    assert (paid["balance"], paid["balance_after"]) == (2000, 1657) and reply(events) == "Total ₹343. Shall I place the order?"
    assert balance(user) == 2000
    assert reply(say("yes")).startswith("Your order is placed!")
    say("yes")
    assert balance(user) == 1657 and count_orders(user) == 1


@pytest.mark.parametrize("answer", ["cash on delivery", "yes, cash on delivery", "cash on delivery kar do", "कैश ऑन डिलीवरी"])
def test_low_balance_then_cash(demo_chat, script, answer):
    user, say = demo_chat
    set_balance(user, 100)
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    assert "cash on delivery" in reply(say("a tasty mysore masala dosa"))
    events = say(answer)  # no step in the script: our code answers
    assert tool_ends(events) == [("preview_order", True)] and "343" in reply(events) and reply(events).count("?") == 1
    assert count_orders(user) == 0
    assert tool_ends(say("yes")) == [("place_order", True)]
    assert count_orders(user) == 1 and balance(user) == 100


def test_low_balance_then_a_yes_orders_nothing(demo_chat, script):
    user, say = demo_chat
    set_balance(user, 100)
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], [call("preview_order")])
    say("a mysore masala dosa")
    say("yes")
    assert count_orders(user) == 0 and balance(user) == 100


@pytest.mark.parametrize("answer", ["add demo money", "demo money add karo", "डेमो मनी जोड़ो"])
def test_low_balance_then_add_demo_money(demo_chat, script, answer):
    user, say = demo_chat
    set_balance(user, 100)
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    say("a tasty mysore masala dosa")
    events = say(answer)
    text = reply(events)
    assert of_type(events, "preview")[0]["preview"]["wallet"]["balance_after"] == 1657
    assert balance(user) == 2000 and "Total ₹343" in text and text.count("?") == 1 and count_orders(user) == 0
    say("yes")
    assert balance(user) == 1657 and count_orders(user) == 1


def test_add_demo_money_with_an_empty_cart(demo_chat, script):
    user, say = demo_chat
    set_balance(user, 100)
    script()
    assert "Rs 2,000" in reply(say("add demo money")) and balance(user) == 2000


def test_cash_said_before_the_bill(demo_chat, script):
    user, say = demo_chat
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    say("a mysore masala dosa, cash on delivery")
    say("yes")
    assert count_orders(user) == 1 and balance(user) == 2000


def test_two_yeses_above_2000_in_the_chat(demo_chat, script):
    user, say = demo_chat
    user.patch("/api/me", {"wallet_limit": 5000})
    script([call("add_to_cart", dish_id=DISH, quantity=6)], [call("preview_order")])
    say("6 tasty mysore masala dosa")
    text = reply(say("yes"))
    assert "₹2,000 need a second yes" in text and "Total ₹2,058" in text and text.count("?") == 1 and balance(user) == 5000
    say("yes")
    assert balance(user) == 2942


def test_the_chat_of_an_eval_user_never_mentions_a_wallet(chat, script):
    user, say = chat()
    seen = script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "We take only this order.")
    texts = [reply(say(m)) for m in ("a tasty mysore masala dosa", "yes")]
    assert not any("wallet" in text or "demo money" in text for text in texts) and count_orders(user) == 1
    assert "wallet" not in seen[0]["system"].split("THIS USER")[1].lower()


@pytest.mark.parametrize("message, start", [
    ("cancel my order", "Your order is cancelled. Rs 343 of demo money is back in your demo wallet. You now have Rs 2,000."),
    ("mera order cancel kar do", "Aapka order cancel ho gaya."), ("मेरा ऑर्डर कैंसल कर दो", "आपका ऑर्डर कैंसल हो गया।"),
])
def test_cancel_in_the_chat_says_the_real_balance(demo_chat, script, message, start):
    """On the live site the model once told an old balance after a cancel. Now our code writes this answer."""
    user, say = demo_chat
    script([call("cancel_order", order_id=order_id(user))], "You have Rs 1,657.")
    text = reply(say(message))
    assert text.startswith(start) and "Rs 2,000" in text and "1,657" not in text and balance(user) == 2000


def test_cancel_answers_the_new_balance(demo):
    assert demo.cancel(order_id(demo)).json()["wallet_left"] == 2000


# ---------- "Pay with" is there for everybody ----------

@pytest.fixture
def plain_chat(chat, script, signed_up):
    """A user with an account: no demo wallet yet, and no eval user."""
    user, say = chat()
    user.headers = signed_up.headers
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")])
    say("a tasty dosa")
    return user, say


@pytest.mark.parametrize("words", ["Demo wallet", "Demo wallet से pay करो", "pay with my demo wallet"])
def test_choosing_the_wallet_turns_it_on(plain_chat, words):
    user, say = plain_chat
    assert user.get("/api/me").json()["wallet_limit"] is None
    events = say(words)
    paying = of_type(events, "preview")[0]["preview"]["wallet"]
    assert (paying["payment"], paying["balance"]) == ("wallet", 2000) and count_orders(user) == 0
    say("yes")
    assert count_orders(user) == 1 and balance(user) == 2000 - 343


def test_cash_works_without_a_wallet(plain_chat):
    user, say = plain_chat
    events = say("cash on delivery")
    assert of_type(events, "preview") and reply(events).endswith("Shall I place the order?")
    say("yes")
    assert count_orders(user) == 1 and user.get("/api/me").json()["wallet_limit"] is None


def test_an_eval_user_never_gets_a_wallet(chat, script):
    user, say = chat()
    script([call("add_to_cart", dish_id=DISH)], [call("preview_order")], "You pay in cash.")
    say("a tasty dosa")
    say("pay with my demo wallet")
    assert user.get("/api/me").json()["wallet_limit"] is None


@pytest.mark.parametrize("question, words", [
    ("how did I pay?", "Rs 343 from your demo wallet"), ("payment kaise hua?", "demo wallet se Rs 343"), ("पेमेंट कैसे हुआ?", "demo wallet से Rs 343"),
    ("पैसे कैसे दिए?", "demo wallet से Rs 343"), ("how is it paid?", "Rs 343 from your demo wallet"),
])
def test_after_the_order_genie_says_how_it_was_paid(plain_chat, script, question, words):
    _, say = plain_chat
    say("Demo wallet")
    say("yes")
    assert script() == [] and words in reply(say(question))


def test_after_a_cash_order_she_says_cash(plain_chat, script):
    _, say = plain_chat
    say("yes")
    script()
    assert "Cash on delivery (simulated), Rs 343" in reply(say("how did I pay?"))
