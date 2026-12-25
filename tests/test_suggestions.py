"""The usual dish. It must be checked again every time, because the profile, the menu or the opening can change."""
import pytest

from app.db import transaction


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
