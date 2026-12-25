"""The best deal: the same dish of other open restaurants, after every safety rule. Our code picks it."""
import pytest

from app.chat_rules import bill_text
from tests.test_chat import call, chat, of_type, script  # noqa: F401
from tests.test_orders import run_sql as execute

HINGLISH, HINDI = "Hinglish", "Hindi in Devanagari script"


def run_sql(sql, *values):
    result = execute(sql, *values)
    return result.fetchall() if result.description else None


# Gulab Jamun (Regular) in Bengaluru: Rs 126 at Desi Cafe 55, then Rs 148 at two places, Rs 156, Rs 186 and Rs 223.
CHEAPEST, NEXT, EXPENSIVE = "D1364", "D0169", "D2574"


@pytest.fixture
def change():
    """Change a row for one test and put the old value back."""
    undo = []

    def set_value(table, id, column, value):
        old = run_sql(f"SELECT {column} AS old FROM {table} WHERE id = %s", id)
        undo.append((f"UPDATE {table} SET {column} = %s WHERE id = %s", old[0]["old"], id))
        run_sql(f"UPDATE {table} SET {column} = %s WHERE id = %s", value, id)
    yield set_value
    for step in reversed(undo):
        run_sql(*step)


def deal(user, dish_id, quantity=1, **body):
    user.add(dish_id, quantity=quantity, replace_cart=True)
    return user.preview(**body).json()["deal"]


def reply(events):
    return "".join(e["text"] for e in of_type(events, "text"))


# ---------- The rule ----------

def test_the_lowest_final_bill_wins(make_user):
    found = deal(make_user(), CHEAPEST)
    assert found["is_best"] and found["same_size"] and found["total"] == 126 and found["other"]["total"] == 148


def test_a_better_deal_elsewhere(make_user):
    user = make_user()
    found = deal(user, EXPENSIVE)
    assert not found["is_best"] and found["other"]["total"] == 126 and found["other"]["restaurant"] == "Desi Cafe 55"
    assert user.cart()["items"][0]["dish_id"] == EXPENSIVE  # we never switch


def test_the_quantity_counts(make_user):
    found = deal(make_user(), CHEAPEST, quantity=3)
    assert (found["total"], found["other"]["total"]) == (378, 444)


def test_same_price_then_the_better_rating_then_the_faster_one(make_user, change):
    user = make_user()
    found = deal(user, CHEAPEST)
    assert found["other"]["dish_id"] == NEXT  # rated 4.8. The other two for Rs 148 have 4.3 and 3.4
    change("dishes", NEXT, "price", 126)
    assert not deal(user, CHEAPEST)["is_best"] and deal(user, NEXT)["is_best"]


def test_the_time_is_the_real_difference(make_user):
    user = make_user()
    here, there = [user.add(id, replace_cart=True).json()["eta_minutes"] for id in (CHEAPEST, NEXT)]
    assert deal(user, CHEAPEST)["other"]["minutes_later"] == there - here


# ---------- Only what this user can order ----------

def test_a_closed_restaurant_is_not_compared(make_user, change):
    change("restaurants", "R055", "is_open", False)
    found = deal(make_user(), NEXT)
    assert found["is_best"] and found["other"]["restaurant"] != "Desi Cafe 55"


def test_a_dish_with_the_users_allergy_is_not_compared(make_user, change):
    change("dishes", CHEAPEST, "allergens", ["peanut"])
    user = make_user(allergens=["peanut"])
    assert deal(user, NEXT)["is_best"]
    change("dishes", CHEAPEST, "allergens", None)  # not known
    assert deal(user, NEXT)["is_best"]


def test_the_diet_counts(make_user, change):
    change("dishes", CHEAPEST, "veg_type", "egg")
    assert deal(make_user(diet="veg"), NEXT)["is_best"]


def test_the_budget_counts_for_the_whole_bill(make_user):
    for found in (deal(make_user(budget=140), CHEAPEST), deal(make_user(), CHEAPEST, quantity=2, budget=260)):
        assert found is None or not found["same_size"]  # every other one in this size is over the budget
        assert found is None or found["other"]["total"] <= 260


def test_another_city_is_not_compared(make_user, find_dish):
    found = deal(make_user(), CHEAPEST)
    city = run_sql("SELECT city FROM restaurants WHERE name = %s", found["other"]["restaurant"])[0]["city"]
    assert city == "Bengaluru"


# ---------- Sizes and carts ----------

def test_another_size_is_never_called_a_better_deal(make_user):
    found = deal(make_user(), "D0001")  # only Chaat Hub 1 has a Mysore Masala Dosa without a size
    assert not found["same_size"] and not found["is_best"]
    assert found["other"]["name"] == "Mysore Masala Dosa (Regular)" and found["other"]["restaurant"] == "Sweet Corner 85"


def test_a_cart_with_two_dishes_is_compared_as_a_whole(make_user):
    user = make_user()
    user.add("D0608", replace_cart=True)  # Dal Makhani of Dosa Co 25
    alone = user.preview().json()["deal"]
    assert alone["is_best"] and alone["same_size"]
    second = run_sql("SELECT id FROM dishes WHERE restaurant_id = 'R025' AND name NOT IN (SELECT name FROM dishes WHERE restaurant_id <> 'R025') "
                     "AND name NOT LIKE 'Dal Makhani%%' ORDER BY id LIMIT 1")
    if second:  # nobody else sells both
        user.add(second[0]["id"])
        assert user.preview().json()["deal"] is None


# ---------- The words ----------

def text_of(language, **found):
    other = {"dish_id": "D1", "name": "Dosa (Large)", "restaurant": "Chaat Hub 1", "total": 228, "minutes_later": -5, "rating": 4.1}
    base = {"is_best": True, "same_size": True, "total": 184, "rating": 4.3, "other": {**other, **found.pop("other", {})}}
    bill = {"restaurant": {"name": "Dosa Co 25"}, "eta_minutes": 20, "item_total": 184, "delivery_fee": 0, "tax": 0, "total": 184, "budget": None,
            "wallet": None, "items": [{"name": "Dosa", "quantity": 1, "line_total": 184}], "deal": {**base, **found}}
    return bill_text(bill, language)


def test_the_best_deal_line():
    assert "\nBest deal: Rs 184 here. The next option is Rs 228, 5 minutes faster.\n" in text_of("English")
    assert "5 minutes slower" in text_of("English", other={"minutes_later": 5})
    assert "1 minute slower" in text_of("English", other={"minutes_later": 1})
    assert "just as fast" in text_of("English", other={"minutes_later": 0})
    assert "4.8" in text_of("English", other={"rating": 4.8}) and "4.1" not in text_of("English")


@pytest.mark.parametrize("language", ["English", HINGLISH, HINDI])
def test_equal_prices_say_that_the_rating_decided(language):
    text = text_of(language, other={"total": 184, "minutes_later": -20})  # rated 4.1, and this one 4.3
    assert "4.1" in text and "4.3" in text


@pytest.mark.parametrize("language", ["English", HINGLISH, HINDI])
def test_the_deal_lines_in_three_languages(language):
    best = text_of(language)
    better = text_of(language, is_best=False, other={"total": 151})
    size = text_of(language, is_best=False, same_size=False, other={"total": 151})
    assert "size" in size or "साइज़" in size
    assert "Rs 184" in best and "Rs 228" in best and "5" in best
    assert "Rs 151" in better and "Chaat Hub 1" in better
    assert "Dosa (Large)" in size and "Rs 151" in size and "Chaat Hub 1" in size
    for text in (best, better, size):
        assert text.count("?") == 1 and not any(app in text.lower() for app in ("swiggy", "zomato"))


# ---------- In the search and the chat ----------

def test_search_names_the_best_deals(make_user):
    found = make_user().get("/api/restaurants", query="gulab jamun").json()["best_deals"]
    assert [d["restaurant"] for d in found if d["name"] == "Gulab Jamun (Regular)"] == ["Desi Cafe 55"]
    assert len({d["name"] for d in found}) == len(found)


def test_search_for_one_restaurant_stays_there(make_user):
    found = make_user().get("/api/restaurants", query="gulab jamun Green Cafe 103").json()["best_deals"]
    assert {d["restaurant"] for d in found} <= {"Green Cafe 103"}


def test_the_model_sees_the_best_deal_first(chat, script):
    _, say = chat()
    seen = script([call("search_restaurants", query="gulab jamun")], "Here they are.")
    say("gulab jamun")
    options = seen[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]["options"]
    regular = [o for o in options if o["name"] == "Gulab Jamun (Regular)"]
    assert regular[0]["dish_id"] == CHEAPEST and regular[0]["best_deal"] is True and len(options) <= 10
    assert not any(o.get("best_deal") for o in regular[1:])


def test_a_better_deal_is_mentioned_once(chat, script):
    user, say = chat()
    script([call("add_to_cart", dish_id=EXPENSIVE)], [call("preview_order")], [call("add_to_cart", dish_id=EXPENSIVE)], [call("preview_order")])
    first = reply(say("gulab jamun from Green Cafe 103"))
    second = reply(say("one more"))
    assert "Desi Cafe 55" in first and "Desi Cafe 55" not in second
    assert user.cart()["restaurant"]["name"] == "Green Cafe 103"


def test_a_question_before_a_tool_call_is_dropped(chat, script):
    """The model once asked "shall I add it?" and added it in the same step. Then the user saw two questions."""
    _, say = chat()
    script([{"text": "It is rated 4.1. Shall I add it?"}, call("add_to_cart", dish_id=CHEAPEST), call("preview_order")])
    text = reply(say("gulab jamun"))
    assert text.count("?") == 1 and "Shall I add it" not in text and "It is rated 4.1." in text


def test_a_question_without_a_tool_call_stays(chat, script):
    _, say = chat()
    script([{"text": "I have two ideas. Sweet or spicy? "}, {"text": "Tell me."}])
    assert reply(say("something nice")) == "I have two ideas. Sweet or spicy? Tell me."
