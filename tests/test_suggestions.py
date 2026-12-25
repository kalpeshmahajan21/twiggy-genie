"""The usual dish and the time of day. The usual dish must be checked again every time, because the profile, the menu or the opening can change."""
from datetime import datetime, timezone

import pytest

from app import suggestions, users
from app.db import transaction
from app.suggestions import INDIA, MEAL_DISHES, meal_at, meal_fact


def account(user):
    return users.user_from_token(user.headers["Authorization"].split(" ")[1])


def run_sql(sql, *values):
    with transaction() as conn:
        conn.execute(sql, values)


@pytest.fixture
def order(find_dish):
    """order(user, dish, quantity) places one real order."""
    def place(user, dish, quantity=1):
        assert user.add(dish["id"], quantity=quantity, replace_cart=True).status_code == 200
        answer = user.place(user.preview().json()["confirmation_id"]).json()
        assert answer["status"] == "placed"
        return answer["order"]
    return place


@pytest.fixture
def dish(find_dish):
    return find_dish("d.veg_type = 'nonveg' AND d.allergens = '{dairy}' AND d.price < 500")


def usual(user):
    answer = user.get("/api/suggestions")
    assert answer.status_code == 200, answer.text
    return answer.json()["usual"]


def test_no_usual_before_the_second_order(make_user, order, dish):
    user = make_user()
    assert usual(user) is None
    order(user, dish)
    assert usual(user) is None  # once is not a habit


def test_the_usual_is_the_dish_ordered_most(make_user, order, dish, find_dish):
    user = make_user()
    other = find_dish("d.name LIKE 'Idli Sambar%%'")
    order(user, dish, quantity=1)
    order(user, dish, quantity=2)
    order(user, other)
    found = usual(user)
    assert (found["dish_id"], found["name"], found["price"]) == (dish["id"], dish["name"], dish["price"])
    assert found["times_ordered"] == 2
    assert found["quantity"] == 2  # as in the newest order
    assert found["can_order"] is True and found["reasons"] == []
    assert usual(make_user()) is None  # never from someone else


def test_a_cancelled_order_does_not_count(make_user, order, dish):
    user = make_user()
    order(user, dish)
    user.cancel(order(user, dish)["id"])
    assert usual(user) is None


@pytest.mark.parametrize("change, reason", [
    ({"allergens": ["dairy"]}, "contains your allergen: dairy"),
    ({"allergens": ["sesame"]}, "cannot check"),
    ({"diet": "veg"}, "vegetarian"),
    ({"budget": 50}, "budget"),
    ({"city": "Pune"}, "city"),
])
def test_the_usual_is_checked_against_the_profile_of_today(make_user, order, dish, change, reason):
    user = make_user()
    order(user, dish)
    order(user, dish)
    assert user.patch("/api/me", change).status_code == 200
    found = usual(user)
    assert found["can_order"] is False
    assert any(reason in text for text in found["reasons"]), found["reasons"]


def test_a_closed_restaurant_and_a_new_price(make_user, order, dish):
    user = make_user()
    order(user, dish)
    order(user, dish)
    try:
        run_sql("UPDATE dishes SET price = price + 7 WHERE id = %s", dish["id"])
        assert usual(user)["price"] == dish["price"] + 7
        run_sql("UPDATE restaurants SET is_open = FALSE WHERE id = %s", dish["restaurant_id"])
        found = usual(user)
        assert found["can_order"] is False and "the restaurant is closed now" in found["reasons"]
    finally:
        run_sql("UPDATE dishes SET price = %s WHERE id = %s", dish["price"], dish["id"])
        run_sql("UPDATE restaurants SET is_open = TRUE WHERE id = %s", dish["restaurant_id"])


def test_needs_a_login(client):
    assert client.get("/api/suggestions").status_code == 401


# ---------- Time of day ----------

def at(hour, minute=0):
    """A moment when the clock in India shows this time."""
    return datetime(2026, 12, 26, hour, minute, tzinfo=INDIA)


@pytest.mark.parametrize("hour, minute, meal", [
    (6, 0, "breakfast"), (10, 59, "breakfast"), (11, 0, "lunch"), (15, 59, "lunch"), (16, 0, "snacks"),
    (19, 0, "dinner"), (22, 59, "dinner"), (23, 0, "late night"), (0, 30, "late night"), (5, 59, "late night"),
])
def test_the_meal_follows_the_clock_in_india(hour, minute, meal):
    assert meal_at(at(hour, minute)) == meal


def test_the_server_clock_may_be_in_another_time_zone():
    assert meal_at(datetime(2026, 12, 26, 2, 30, tzinfo=timezone.utc)) == "breakfast"  # 08:00 in India


def test_every_dish_in_our_list_is_in_the_dataset(database):
    with transaction() as conn:
        names = {row["name"].split(" (")[0] for row in conn.execute("SELECT DISTINCT name FROM dishes")}
    for meal, dishes in MEAL_DISHES.items():
        assert set(dishes) <= names, meal


@pytest.fixture
def clock(monkeypatch):
    return lambda hour: monkeypatch.setattr(suggestions, "now", lambda: at(hour))


@pytest.mark.parametrize("hour", [8, 13, 17, 20, 23])
def test_suggests_three_different_dishes_for_the_meal(make_user, clock, hour):
    clock(hour)
    user = make_user(budget=400)
    found = user.get("/api/suggestions").json()
    names = [dish["name"].split(" (")[0] for dish in found["dishes"]]
    assert found["meal"] == meal_at(at(hour))
    assert len(names) == len(set(names)) == 3
    assert set(names) <= set(MEAL_DISHES[found["meal"]])
    assert all(dish["price"] <= 400 for dish in found["dishes"])


def test_suggestions_follow_diet_allergies_and_opening(make_user, clock):
    clock(20)
    user = make_user(diet="veg", allergens=["dairy"], city="Mumbai")
    dishes = user.get("/api/suggestions").json()["dishes"]
    with transaction() as conn:
        rows = conn.execute("SELECT d.*, r.is_open, r.city FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id "
                            "WHERE d.id = ANY(%s)", ([dish["dish_id"] for dish in dishes],)).fetchall()
    assert rows
    for row in rows:
        assert row["veg_type"] == "veg" and row["is_open"] and row["city"] == "Mumbai"
        assert row["allergens"] is not None and "dairy" not in row["allergens"]


def test_nothing_safe_means_no_suggestions(make_user):
    assert make_user(allergens=["sesame"]).get("/api/suggestions").json()["dishes"] == []


def test_the_model_knows_the_meal_and_only_our_own_dish_names(clock, make_user):
    clock(8)
    facts = meal_fact(suggestions.suggest(account(make_user())))
    assert "breakfast" in facts
    assert any(name in facts for name in MEAL_DISHES["breakfast"])
    assert "(" not in facts  # no size, no restaurant: only names from our own list
