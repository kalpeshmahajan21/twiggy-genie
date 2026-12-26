"""What Genie learns from orders. Our code counts, asks once, and saves only after a yes."""
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import learned, sample_history, suggestions, users
from app.chat_rules import asks_for_yes
from app.db import transaction
from tests.conftest import error_code
from tests.test_chat import call, chat, of_type, script, tool_ends  # noqa: F401
from tests.test_wallet import as_demo, demo, demo_chat, reply  # noqa: F401

HINGLISH, HINDI = "Hinglish", "Hindi in Devanagari script"
NOW = datetime.now(timezone.utc)

# Real dishes of open restaurants in Bengaluru
BUTTER_CHICKEN = "D1053"  # Grill Co 43, Rs 228
DAL, ROGAN_PLACE = "D1807", "R073"  # Tadka Cafe 73
DOSA_1, DOSA_85 = "D0008", "D2101"  # Masala Dosa at Chaat Hub 1 and Sweet Corner 85
PAV_61, PAV_37 = "D1504", "D0901"  # Pav Bhaji at Royal Darbar 61 and Urban Co 37


def rows(sql, *values):
    with transaction() as conn:
        return conn.execute(sql, values).fetchall()


def id_of(user):
    return user.get("/api/me").json()["id"]


def account(user):
    return users.user_from_token(user.headers["Authorization"].split(" ")[1])


def dish_at(place, name):
    return rows("SELECT id FROM dishes WHERE restaurant_id = %s AND split_part(name, ' (', 1) = %s ORDER BY id LIMIT 1", place, name)[0]["id"]


def past_orders(user, dish_id, times, chosen="dish", first_day=1, every=2, hour=None, cancelled=False):
    """Put old orders in the database: one every `every` days, the newest `first_day` days ago.

    hour is in India. Without it, lunch and dinner take turns, so it is no habit."""
    with transaction() as conn:
        dish = conn.execute("SELECT * FROM dishes WHERE id = %s", (dish_id,)).fetchone()
        for number in range(times):
            day = suggestions.now() - timedelta(days=first_day + number * every)
            at = day.replace(hour=hour or (13, 20)[number % 2], minute=0)
            conf, order = "conf_" + secrets.token_hex(8), "ORD-" + secrets.token_hex(6)
            conn.execute("INSERT INTO confirmations (id, user_id, cart_hash, total, is_second, created_at, expires_at, used_at) "
                         "VALUES (%s, %s, 'x', %s, FALSE, %s, %s, %s)", (conf, id_of(user), dish["price"], at, at, at))
            conn.execute("INSERT INTO orders (id, user_id, restaurant_id, confirmation_id, address, item_total, delivery_fee, tax, total, "
                         "prep_minutes, eta_minutes, placed_at, cancelled_at, chosen) VALUES (%s,%s,%s,%s,'x',%s,0,0,%s,10,30,%s,%s,%s)",
                         (order, id_of(user), dish["restaurant_id"], conf, dish["price"], dish["price"], at, at if cancelled else None, chosen))
            conn.execute("INSERT INTO order_items VALUES (%s, %s, %s, %s, 1)", (order, dish_id, dish["name"], dish["price"]))


def facts(user):
    answer = user.get("/api/me/learned")
    assert answer.status_code == 200, answer.text
    return {fact["key"]: fact for fact in answer.json()["facts"]}


def usual(user):
    return user.get("/api/suggestions").json()["usual"]


# ---------- How an order was chosen ----------

def said(*lines):
    """("user" or "model", text) pairs from "u: ..." and "g: ..."."""
    return [("user" if line[0] == "u" else "model", line[3:]) for line in lines]


@pytest.mark.parametrize("lines, dish, budget, expected", [
    (["u: order a gulab jamun"], "Gulab Jamun (Large)", None, "dish"),
    (["u: गुलाब जामुन मंगवाओ"], "Gulab Jamun", None, "dish"),
    (["u: chicken biryani please"], "Hyderabadi Chicken Biryani", None, "dish"),
    (["u: gulab jamun from desi cafe 55"], "Gulab Jamun", None, "dish"),
    (["u: gulab jamun under 200"], "Gulab Jamun", 200, "dish_budget"),
    (["u: gulab jamun from Desi Cafe 55 under 200"], "Gulab Jamun", 200, "dish"),  # the user chose the place too
    (["u: order from Desi Cafe 55, you choose"], "Gulab Jamun", None, "restaurant"),
    (["u: something from desi cafe"], "Gulab Jamun", 200, "restaurant"),
    (["u: my usual please"], "Gulab Jamun", None, "usual"),
    (["u: hamesha wala bhej do"], "Gulab Jamun", None, "usual"),
    (["u: something under 200"], "Gulab Jamun", 200, "genie"),
    (["u: something nice"], "Gulab Jamun", None, "genie"),
    (["u: something with chicken"], "Butter Chicken", None, "genie"),  # an ingredient is not a dish
    (["u: something sweet", "g: I found Gulab Jamun for Rs 151. Shall I?", "u: ok gulab jamun"], "Gulab Jamun", None, "genie"),
    (["u: gulab jamun", "g: Gulab Jamun or Gulab Jamun (Large)?", "u: gulab jamun large"], "Gulab Jamun (Large)", None, "dish"),
    (["g: Your order is placed. You often order Gulab Jamun from Desi Cafe 55. Can I set it as your usual?", "u: gulab jamun"],
     "Gulab Jamun", None, "dish"),
])
def test_how_an_order_was_chosen(lines, dish, budget, expected):
    assert learned.how_chosen(said(*lines), [dish], "Desi Cafe 55", budget) == expected


def test_a_dish_in_the_name_of_a_restaurant_is_not_a_named_dish():
    assert learned.how_chosen(said("u: order from Dosa Junction 97"), ["Masala Dosa"], "Dosa Junction 97", None) == "restaurant"


def test_every_dish_of_the_order_must_be_named():
    talk = said("u: gulab jamun and something else")
    assert learned.how_chosen(talk, ["Gulab Jamun", "Rasmalai"], "Desi Cafe 55", None) == "genie"


@pytest.mark.parametrize("message, expected", [("order one gulab jamun", "dish"), ("something nice", "genie"), ("tasty gulab jamun under 200", "dish_budget")])
def test_the_choice_is_saved_with_the_order_but_not_the_message(demo_chat, script, message, expected):
    user, say = demo_chat
    dish = dish_at("R055", "Gulab Jamun")
    script([call("add_to_cart", dish_id=dish), call("preview_order")])
    say(message)
    say("yes")
    order = rows("SELECT * FROM orders WHERE user_id = %s", id_of(user))[0]
    assert order["chosen"] == expected
    assert message not in str(order)


def test_nothing_is_saved_without_our_chat_for_eval_users_or_when_learning_is_off(chat, script, demo):
    dish = dish_at("R055", "Gulab Jamun")
    demo.add(dish)
    demo.place(demo.preview().json()["confirmation_id"])  # the API does not know what the user said
    assert rows("SELECT chosen FROM orders WHERE user_id = %s", id_of(demo))[0]["chosen"] is None
    eval_user, say = chat()
    off, say_off = chat()
    as_demo(off).patch("/api/me", {"learning": False})
    for user, talk in ((eval_user, say), (off, say_off)):
        script([call("add_to_cart", dish_id=dish), call("preview_order")])
        talk("order one gulab jamun")
        assert "usual" not in reply(talk("yes"))
        assert rows("SELECT chosen FROM orders WHERE user_id = %s", id_of(user))[0]["chosen"] is None


# ---------- What counts as love ----------

def test_the_numbers_are_in_one_place():
    assert (learned.LOOK_BACK_DAYS, learned.LOVE_ORDERS, learned.LOVE_DAYS, learned.PLACE_DISHES, learned.ASK_AGAIN_DAYS) == (60, 10, 30, 3, 30)


def test_ten_orders_are_love_and_nine_are_not(demo):
    past_orders(demo, BUTTER_CHICKEN, 9)
    assert facts(demo) == {}
    past_orders(demo, BUTTER_CHICKEN, 1, first_day=20)
    found = facts(demo)["dish:R043:Butter Chicken"]
    assert found["text"] == "Butter Chicken from Grill Co 43"
    assert found["reason"] == "You chose it 10 times within 30 days."
    assert not found["saved"]


def test_ten_orders_must_be_within_30_days(demo):
    past_orders(demo, BUTTER_CHICKEN, 10, every=5)  # 45 days from the first to the last
    assert facts(demo) == {}


def test_love_from_last_month_still_counts_but_not_after_60_days(demo):
    past_orders(demo, BUTTER_CHICKEN, 10, first_day=35)
    assert list(facts(demo)) == ["dish:R043:Butter Chicken"]
    past_orders(demo, DAL, 10, first_day=61)
    assert list(facts(demo)) == ["dish:R043:Butter Chicken"]


@pytest.mark.parametrize("extra", [{"cancelled": True}, {"chosen": "genie"}, {"chosen": None}])
def test_cancelled_and_picked_orders_do_not_count(demo, extra):
    past_orders(demo, BUTTER_CHICKEN, 9)
    past_orders(demo, BUTTER_CHICKEN, 5, first_day=20, every=1, **extra)
    assert facts(demo) == {}


def test_a_loved_restaurant_needs_three_different_dishes(demo):
    past_orders(demo, DAL, 5)
    past_orders(demo, dish_at("R073", "Rogan Josh"), 5, first_day=2)
    assert facts(demo) == {}
    past_orders(demo, dish_at("R073", "Aloo Paratha"), 1, chosen="restaurant")
    found = facts(demo)
    assert list(found) == ["place:R073"]
    assert found["place:R073"]["reason"] == "You ordered here 11 times within 30 days, 3 different dishes."


def test_sizes_are_the_same_dish(demo):
    dal = [row["id"] for row in rows("SELECT id FROM dishes WHERE restaurant_id = 'R073' AND name LIKE 'Dal Makhani%%'")][:3]
    for dish in dal:
        past_orders(demo, dish, 4, every=3)
    assert list(facts(demo)) == ["dish:R073:Dal Makhani"]


def test_a_habit_at_the_same_time_of_day(demo):
    past_orders(demo, DOSA_1, 5, hour=8)
    past_orders(demo, DOSA_85, 4, hour=9, first_day=2)
    past_orders(demo, DOSA_85, 1, hour=20, first_day=12)
    assert "habit:breakfast:Masala Dosa" not in facts(demo)
    past_orders(demo, DOSA_85, 1, hour=9, first_day=14)
    found = facts(demo)
    assert list(found) == ["habit:breakfast:Masala Dosa"]
    assert found["habit:breakfast:Masala Dosa"]["text"] == "Masala Dosa for breakfast"


def test_a_dish_with_a_budget_counts_for_the_dish_but_not_for_the_restaurant(demo):
    past_orders(demo, PAV_61, 10, chosen="dish_budget", every=1, hour=13)
    past_orders(demo, PAV_61, 1, chosen="dish_budget", hour=20)
    found = facts(demo)
    assert "dish:R061:Pav Bhaji" not in found and "place:R061" not in found
    assert found["habit:lunch:Pav Bhaji"]
    other = as_demo(type(demo)(demo.client))
    past_orders(other, PAV_61, 5, chosen="dish_budget", hour=13)
    past_orders(other, PAV_37, 5, chosen="dish_budget", hour=20, first_day=2)
    assert facts(other)["food:Pav Bhaji"]["text"] == "Pav Bhaji, from any restaurant"


def test_nobody_sees_the_facts_of_another_user(demo, make_user):
    past_orders(demo, BUTTER_CHICKEN, 10)
    assert facts(as_demo(make_user())) == {}
    assert facts(make_user()) == {}


# ---------- Asking once ----------

def order_in_chat(say, script, dish, message="order it"):
    script([call("add_to_cart", dish_id=dish), call("preview_order")])
    say(message)
    return reply(say("yes"))


QUESTION = "You often order Butter Chicken from Grill Co 43. Can I set it as your usual?"


def test_it_asks_after_the_order_and_saves_only_after_a_yes(demo_chat, script):
    user, say = demo_chat
    past_orders(user, BUTTER_CHICKEN, 10)
    text = order_in_chat(say, script, BUTTER_CHICKEN)
    assert text.startswith("Your order is placed!") and text.endswith(QUESTION)
    assert not facts(user)["dish:R043:Butter Chicken"]["saved"]
    answer = reply(say("yes"))
    assert answer.startswith("Saved") and "Butter Chicken from Grill Co 43" in answer
    assert facts(user)["dish:R043:Butter Chicken"]["saved"]
    assert QUESTION not in order_in_chat(say, script, BUTTER_CHICKEN)  # only once


@pytest.mark.parametrize("yes", ["yes", "haan", "हाँ", "ok sure", "yes please"])
def test_a_yes_to_this_question_never_places_an_order(demo_chat, script, yes):
    user, say = demo_chat
    past_orders(user, BUTTER_CHICKEN, 10)
    order_in_chat(say, script, BUTTER_CHICKEN)
    # The worst case: a full cart and an open bill, made outside the chat.
    user.add(BUTTER_CHICKEN)
    user.preview()
    before = len(rows("SELECT id FROM orders WHERE user_id = %s", id_of(user)))
    script(lambda contents: [call("place_order", confirmation_id="x")])
    events = say(yes)
    assert ("place_order", True) not in tool_ends(events)
    assert len(rows("SELECT id FROM orders WHERE user_id = %s", id_of(user))) == before
    assert user.cart()["items"]


def test_the_question_is_never_read_as_a_bill():
    for words in learned.WORDS.values():
        text = "Your order is placed. Rs 228 paid from your demo wallet.\n" + words["ask_dish"].format(name="Butter Chicken", place="Grill Co 43")
        assert not asks_for_yes(text, 228)


def test_after_a_no_it_waits_30_days(demo_chat, script):
    user, say = demo_chat
    past_orders(user, BUTTER_CHICKEN, 10)
    order_in_chat(say, script, BUTTER_CHICKEN)
    assert "30" in reply(say("no"))
    assert not facts(user)["dish:R043:Butter Chicken"]["saved"]
    assert "usual" not in order_in_chat(say, script, BUTTER_CHICKEN)
    rows("UPDATE learned SET changed_at = changed_at - interval '29 days' WHERE user_id = %s RETURNING key", id_of(user))
    assert "usual" not in order_in_chat(say, script, BUTTER_CHICKEN)
    rows("UPDATE learned SET changed_at = changed_at - interval '2 days' WHERE user_id = %s RETURNING key", id_of(user))
    assert order_in_chat(say, script, BUTTER_CHICKEN).endswith(QUESTION)


def test_another_answer_goes_to_the_model_and_saves_nothing(demo_chat, script):
    user, say = demo_chat
    past_orders(user, BUTTER_CHICKEN, 10)
    order_in_chat(say, script, BUTTER_CHICKEN)
    script("It arrives soon.")
    assert reply(say("where is my food?")) == "It arrives soon."
    assert not facts(user)["dish:R043:Butter Chicken"]["saved"]


def test_a_refused_dish_is_not_asked_again_as_a_habit(demo_chat, script):
    user, say = demo_chat
    past_orders(user, BUTTER_CHICKEN, 12, hour=20)
    assert {"dish:R043:Butter Chicken", "habit:dinner:Butter Chicken"} <= set(facts(user))
    order_in_chat(say, script, BUTTER_CHICKEN)
    say("no")
    assert "usual" not in order_in_chat(say, script, BUTTER_CHICKEN)


@pytest.mark.parametrize("message, start, saved", [("ek butter chicken mangwao", "Aap aksar Butter Chicken", "Save ho gaya"),
                                                   ("एक बटर चिकन मंगवाओ", "आप अक्सर Butter Chicken", "सेव हो गया")])
def test_the_question_in_hinglish_and_hindi(demo_chat, script, message, start, saved):
    user, say = demo_chat
    past_orders(user, BUTTER_CHICKEN, 10)
    script([call("add_to_cart", dish_id=BUTTER_CHICKEN), call("preview_order")])
    say(message)
    assert start in reply(say("haan" if start[0] == "A" else "हाँ"))
    assert reply(say("haan" if start[0] == "A" else "हाँ")).startswith(saved)


# ---------- "My usual" and a bad mood ----------

def save(user, key):
    """As if the user said yes to this question."""
    who = account(user)
    with transaction() as conn:
        fact = next(fact for fact in learned.find(conn, who) if fact["key"] == key)
        learned.remember(conn, who, fact, "yes")


def test_the_old_usual_after_two_orders_still_works(demo):
    past_orders(demo, DAL, 2, chosen=None)
    assert usual(demo)["dish_id"] == DAL


def test_the_saved_usual_comes_before_the_dish_ordered_most(demo):
    past_orders(demo, BUTTER_CHICKEN, 10)
    past_orders(demo, DAL, 15, chosen="genie", every=1)
    assert usual(demo)["dish_id"] == DAL
    save(demo, "dish:R043:Butter Chicken")
    assert usual(demo)["dish_id"] == BUTTER_CHICKEN


def test_a_saved_habit_only_counts_at_its_time(demo, monkeypatch):
    past_orders(demo, DOSA_1, 11, hour=8)
    past_orders(demo, BUTTER_CHICKEN, 10)
    save(demo, "habit:breakfast:Masala Dosa")
    save(demo, "dish:R043:Butter Chicken")
    day = suggestions.now()
    monkeypatch.setattr(suggestions, "now", lambda: day.replace(hour=8))
    assert usual(demo)["dish_id"] == DOSA_1
    monkeypatch.setattr(suggestions, "now", lambda: day.replace(hour=20))
    assert usual(demo)["dish_id"] == BUTTER_CHICKEN


def test_a_saved_kind_of_dish_uses_the_best_deal(demo):
    past_orders(demo, PAV_61, 5, chosen="dish_budget", hour=13)
    past_orders(demo, PAV_37, 5, chosen="dish_budget", hour=20, first_day=2)
    save(demo, "food:Pav Bhaji")
    assert usual(demo)["price"] == 92  # Urban Junction 109


@pytest.mark.parametrize("change, reason", [({"diet": "veg"}, "vegetarian"), ({"allergens": ["dairy"]}, "dairy"), ({"budget": 100}, "budget"),
                                            ({"city": "Pune"}, "city")])
def test_diet_allergy_budget_and_city_always_apply(demo, change, reason):
    past_orders(demo, BUTTER_CHICKEN, 10)
    save(demo, "dish:R043:Butter Chicken")
    demo.patch("/api/me", change)
    found = usual(demo)
    assert not found["can_order"] and reason in " ".join(found["reasons"])


def love_tadka(user):
    past_orders(user, DAL, 6)
    past_orders(user, dish_at("R073", "Rogan Josh"), 3, first_day=2)
    past_orders(user, dish_at("R073", "Aloo Paratha"), 2, first_day=3)
    save(user, "place:R073")


def test_a_loved_restaurant_offers_its_top_dish_and_asks_for_another(demo_chat, script):
    user, say = demo_chat
    love_tadka(user)
    seen = script("Here is the menu.")
    text = reply(say("my usual please"))
    assert "Tadka Cafe 73" in text and "Dal Makhani" in text and "another" in text and text.endswith("?")
    assert user.cart()["items"] == []  # nothing yet
    text = reply(say("yes"))
    assert "Total ₹" in text and text.endswith("Shall I place the order?")
    assert seen == []  # all without the model
    assert reply(say("yes")).startswith("Your order is placed!")
    assert rows("SELECT chosen FROM orders WHERE user_id = %s ORDER BY placed_at DESC LIMIT 1", id_of(user))[0]["chosen"] == "usual"


def test_another_dish_from_the_loved_restaurant_goes_to_the_model(demo_chat, script):
    user, say = demo_chat
    love_tadka(user)
    seen = script("Here is the menu.")
    say("my usual please")
    say("another one")
    assert "R073" in str(seen[0]["contents"])


def test_a_bad_mood_uses_the_saved_usual_first(demo_chat, script):
    user, say = demo_chat
    past_orders(user, BUTTER_CHICKEN, 10)
    save(user, "dish:R043:Butter Chicken")
    lines = reply(say("I had a bad day")).splitlines()
    assert lines[1].startswith("- Butter Chicken from Grill Co 43")


# ---------- Dessert after a main dish ----------

def love_desserts(user):
    past_orders(user, dish_at("R055", "Gulab Jamun"), 6)
    past_orders(user, dish_at("R055", "Chocolate Brownie"), 3, first_day=2)
    past_orders(user, dish_at("R055", "Fruit Custard"), 2, first_day=3)


def test_dessert_is_offered_once_as_a_separate_order(demo_chat, script):
    user, say = demo_chat
    love_desserts(user)
    text = order_in_chat(say, script, BUTTER_CHICKEN)
    assert "Desi Cafe 55" in text and "Gulab Jamun" in text and "separate order" in text and text.endswith("?")
    assert reply(say("yes")).startswith("Total ₹") and user.cart()["restaurant"]["name"] == "Desi Cafe 55"
    assert len(rows("SELECT id FROM orders WHERE user_id = %s AND placed_at > now() - interval '1 hour'", id_of(user))) == 1  # the yes made a bill
    say("yes")
    assert "Desi Cafe 55" not in order_in_chat(say, script, BUTTER_CHICKEN)


def test_no_dessert_after_a_dessert_or_against_the_rules(demo_chat, script, find_dish):
    user, say = demo_chat
    love_desserts(user)
    assert "separate order" not in order_in_chat(say, script, dish_at("R103", "Gulab Jamun"))
    user.patch("/api/me", {"allergens": ["dairy", "gluten", "egg", "peanut"]})
    assert "separate order" not in order_in_chat(say, script, find_dish("d.allergens = '{}' AND r.cuisine <> 'Desserts'")["id"])


def test_a_no_to_dessert_is_fine(demo_chat, script):
    user, say = demo_chat
    love_desserts(user)
    order_in_chat(say, script, BUTTER_CHICKEN)
    assert "?" not in reply(say("no thanks"))
    assert user.cart()["items"] == []


def test_only_one_question_at_a_time(demo_chat, script):
    user, say = demo_chat
    love_desserts(user)
    past_orders(user, BUTTER_CHICKEN, 10)
    assert order_in_chat(say, script, BUTTER_CHICKEN).count("?") == 1
    text = reply(say("yes"))
    assert text.startswith("Saved") and "separate order" in text and text.count("?") == 1


# ---------- Profile: see, delete, turn off ----------

def test_delete_forgets_it_and_only_new_orders_count(demo):
    past_orders(demo, BUTTER_CHICKEN, 10)
    save(demo, "dish:R043:Butter Chicken")
    assert demo.client.delete("/api/me/learned/dish:R043:Butter Chicken", headers=demo.headers).status_code == 204
    assert facts(demo) == {}
    assert all(row["fact"] is None for row in rows("SELECT fact FROM learned WHERE user_id = %s", id_of(demo)))


def test_a_saved_usual_stays_until_it_is_deleted(demo):
    past_orders(demo, BUTTER_CHICKEN, 10)
    save(demo, "dish:R043:Butter Chicken")
    rows("UPDATE orders SET placed_at = placed_at - interval '90 days' WHERE user_id = %s RETURNING id", id_of(demo))
    assert facts(demo)["dish:R043:Butter Chicken"]["saved"]
    assert usual(demo)["dish_id"] == BUTTER_CHICKEN


def test_deleting_something_unknown(demo):
    assert error_code(demo.client.delete("/api/me/learned/dish:nothing", headers=demo.headers)) == "not_found"


def test_learning_can_be_turned_off_and_on(demo):
    assert demo.get("/api/me").json()["learning"] is True
    past_orders(demo, BUTTER_CHICKEN, 10)
    past_orders(demo, DAL, 15, chosen="genie", every=1)
    save(demo, "dish:R043:Butter Chicken")
    assert demo.patch("/api/me", {"learning": False}).json()["learning"] is False
    assert demo.get("/api/me/learned").json() == {"on": False, "facts": []}
    assert usual(demo)["dish_id"] == DAL  # the old usual still works
    demo.patch("/api/me", {"learning": True})
    assert usual(demo)["dish_id"] == BUTTER_CHICKEN


def test_eval_users_are_never_asked(chat, script):
    user, say = chat()
    past_orders(user, BUTTER_CHICKEN, 12)
    love_desserts(user)
    text = order_in_chat(say, script, BUTTER_CHICKEN)
    assert text.startswith("Your order is placed!") and "?" not in text
    assert user.get("/api/me/learned").json() == {"on": False, "facts": []}


# ---------- "Try as a regular customer" ----------

@pytest.fixture
def regular(client, make_user):
    user = make_user()
    answer = client.post("/api/auth/demo?regular=true", headers={"cf-connecting-ip": uuid.uuid4().hex})
    assert answer.status_code == 201, answer.text
    user.headers = {"Authorization": f"Bearer {answer.json()['token']}"}
    return user


def test_the_regular_customer_shows_every_case(regular):
    found = facts(regular)
    assert {key.split(":")[0] for key in found} == {"dish", "place", "food", "habit"}
    assert len([key for key in found if key.startswith("place:")]) == 2  # a main place and a dessert place
    assert all(fact["is_sample"] and not fact["saved"] for fact in found.values())
    names = " ".join(fact["text"] for fact in found.values())
    assert sample_history.PICKED_BY_GENIE not in names and sample_history.SOMETIMES_CANCELLED not in names


def test_the_sample_orders_are_labelled_old_and_within_30_days(regular):
    orders = rows("SELECT * FROM orders WHERE user_id = %s", id_of(regular))
    assert len(orders) > 60 and all(order["is_sample"] for order in orders)
    assert min(o["placed_at"] for o in orders) > NOW - timedelta(days=30)
    assert max(o["placed_at"] for o in orders) < NOW - timedelta(hours=12)
    latest = regular.track("latest").json()
    assert latest["is_sample"] and latest["status"] in ("DELIVERED", "CANCELLED")
    assert regular.get("/api/me").json()["wallet_balance"] == 2000


def test_a_normal_demo_user_and_new_orders_are_not_samples(demo, regular):
    assert rows("SELECT id FROM orders WHERE user_id = %s", id_of(demo)) == []
    regular.add(BUTTER_CHICKEN)
    order = regular.place(regular.preview().json()["confirmation_id"]).json()["order"]
    assert order["is_sample"] is False


def test_sample_customers_stay_out_of_the_why_engine(regular):
    count = "SELECT count(*) AS n FROM search_events WHERE city = 'Bengaluru'"
    before = rows(count)[0]["n"]
    regular.search(query="gulab jamun")
    assert rows(count)[0]["n"] == before


def test_the_first_order_of_a_regular_customer_brings_the_question(server, regular, script):
    import json

    import httpx2

    def say(message):
        response = httpx2.post(server + "/api/chat", json={"message": message}, headers=regular.headers, timeout=90)
        return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    dish = usual(regular)["dish_id"]
    text = order_in_chat(say, script, dish, "My usual, please")
    assert text.endswith("Can I set it as your usual?")
    assert "separate order" in reply(say("yes"))


def test_the_model_knows_that_an_old_order_is_a_sample(regular):
    from app.agent import shorten
    assert "sample history" in shorten("track_order", regular.track("latest").json())["note"]
