"""The safety tests from section 12 of the build spec, plus tracking and cancelling."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from app.db import transaction
from app.orders import order_status
from tests.conftest import error_code

# These tests change prices and opening, so they use a restaurant no other test file uses.
DISH = "D0451"  # from R019, Bengaluru


def run_sql(sql, *values):
    with transaction() as conn:
        return conn.execute(sql, values)


def count_orders(user):
    user_id = user.get("/api/me").json()["id"]
    with transaction() as conn:
        return conn.execute("SELECT count(*) AS n FROM orders WHERE user_id = %s", (user_id,)).fetchone()["n"]


def rejected(response, code):
    """The call failed with this code and a real sentence an agent can act on."""
    assert response.status_code >= 400, response.text
    assert error_code(response) == code
    assert 15 < len(response.json()["error"]["message"]) < 300
    return True


@pytest.fixture
def set_price():
    """Change the price of DISH, and put it back after the test."""
    with transaction() as conn:
        before = conn.execute("SELECT price FROM dishes WHERE id = %s", (DISH,)).fetchone()["price"]
    yield lambda price: run_sql("UPDATE dishes SET price = %s WHERE id = %s", price, DISH)
    run_sql("UPDATE dishes SET price = %s WHERE id = %s", before, DISH)


@pytest.fixture
def ready(make_user):
    """A user who has one dish in the cart and a fresh confirmation id."""
    def make(quantity=1, **profile):
        user = make_user(**profile)
        assert user.add(DISH, quantity=quantity).status_code == 200
        response = user.preview()
        assert response.status_code == 200, response.text
        return user, response.json()
    return make


# ---------- Preview ----------

def test_preview_shows_the_full_bill(ready):
    user, preview = ready(quantity=2)
    cart = user.cart()
    for field in ("restaurant", "items", "item_total", "delivery_fee", "tax", "total", "eta_minutes"):
        assert preview[field] == cart[field]
    assert preview["total"] == preview["item_total"] + preview["delivery_fee"] + preview["tax"]
    assert preview["address"] == user.get("/api/me").json()["address"]
    life = datetime.fromisoformat(preview["expires_at"]) - datetime.now(timezone.utc)
    assert timedelta(minutes=9) < life <= timedelta(minutes=10, seconds=30)
    assert count_orders(user) == 0


def test_preview_warns_about_budget(make_user, set_price):
    set_price(300)
    user = make_user(budget=300)
    user.add(DISH)
    assert user.preview().json()["budget_warning"] is None  # exactly on budget is fine
    assert "299" in user.preview(budget=299).json()["budget_warning"]  # the request beats the profile
    user.add(DISH)
    assert "300" in user.preview().json()["budget_warning"]
    assert user.preview(budget=600).json()["budget_warning"] is None


def test_no_budget_means_no_warning(ready):
    assert ready()[1]["budget_warning"] is None


def test_preview_of_an_empty_cart(make_user):
    assert rejected(make_user().preview(), "empty_cart")


# ---------- Placing: the confirmation id ----------

def test_place_order(ready):
    user, preview = ready(quantity=2)
    result = user.place(preview["confirmation_id"]).json()
    assert result["status"] == "placed" and result["confirmation_id"] is None
    order = result["order"]
    assert order["status"] == "PLACED"
    assert (order["total"], order["items"]) == (preview["total"], preview["items"])
    assert user.cart()["items"] == []
    assert user.track(order["id"]).json()["id"] == order["id"]


def test_no_confirmation_id(ready, client):
    user, _ = ready()
    assert client.post("/api/orders", json={}, headers=user.headers).status_code == 422
    assert client.post("/api/orders", json={"confirmation_id": None}, headers=user.headers).status_code == 422
    assert rejected(user.place(""), "unknown_confirmation")
    assert count_orders(user) == 0


def test_made_up_id(ready):
    user, _ = ready()
    assert rejected(user.place("conf_made_up"), "unknown_confirmation")
    assert count_orders(user) == 0


def test_expired_id(ready):
    user, preview = ready()
    run_sql("UPDATE confirmations SET expires_at = now() - interval '1 second' WHERE id = %s",
            preview["confirmation_id"])
    assert rejected(user.place(preview["confirmation_id"]), "confirmation_expired")
    assert count_orders(user) == 0


def test_used_id(ready):
    user, preview = ready()
    order_id = user.place(preview["confirmation_id"]).json()["order"]["id"]
    again = user.place(preview["confirmation_id"])
    assert rejected(again, "confirmation_used")
    assert order_id in again.json()["error"]["message"]  # the agent learns the order did go through
    user.add(DISH)  # the same cart again must not bring the old id back to life
    assert rejected(user.place(preview["confirmation_id"]), "confirmation_used")
    assert count_orders(user) == 1


def test_older_preview_dies_when_an_order_is_placed(ready):
    user, old = ready()
    user.place(user.preview().json()["confirmation_id"])
    user.add(DISH)
    assert rejected(user.place(old["confirmation_id"]), "confirmation_used")
    assert count_orders(user) == 1


def test_another_users_id(ready):
    alice, preview = ready()
    bob, _ = ready()  # the same cart, so only the owner check can stop this
    assert rejected(bob.place(preview["confirmation_id"]), "unknown_confirmation")
    assert count_orders(alice) == count_orders(bob) == 0
    assert alice.place(preview["confirmation_id"]).json()["status"] == "placed"  # still good for its owner


# ---------- Placing: nothing changed since the preview ----------

def test_cart_changed(ready):
    user, preview = ready()
    user.add(DISH)
    assert rejected(user.place(preview["confirmation_id"]), "cart_changed")
    assert count_orders(user) == 0


def test_cart_emptied(ready):
    user, preview = ready()
    user.add(DISH, quantity=0, mode="set")
    assert rejected(user.place(preview["confirmation_id"]), "cart_changed")


def test_price_changed(ready, set_price):
    user, preview = ready()
    set_price(preview["total"] - 1)  # even a lower price needs a new preview
    assert rejected(user.place(preview["confirmation_id"]), "cart_changed")
    assert count_orders(user) == 0


def test_address_changed(ready):
    user, preview = ready()
    user.patch("/api/me", {"address": "221B Baker Street"})
    assert rejected(user.place(preview["confirmation_id"]), "cart_changed")


def test_restaurant_closed_after_preview(ready):
    user, preview = ready()
    run_sql("UPDATE restaurants SET is_open = FALSE WHERE id = 'R019'")
    try:
        assert rejected(user.preview(), "restaurant_closed")
        assert rejected(user.place(preview["confirmation_id"]), "restaurant_closed")
    finally:
        run_sql("UPDATE restaurants SET is_open = TRUE WHERE id = 'R019'")
    assert count_orders(user) == 0


# ---------- Placing: allergens and diet ----------

@pytest.mark.parametrize("condition, change", [
    ("'peanut' = ANY(d.allergens)", {"allergens": ["peanut"]}),
    ("d.veg_type = 'veg' AND NOT d.jain_friendly", {"diet": "jain"}),
    ("d.veg_type = 'nonveg'", {"diet": "veg"}),
])
def test_dish_that_became_unsafe_is_blocked(make_user, find_dish, condition, change):
    dish = find_dish(condition)
    user = make_user()
    user.add(dish["id"])
    preview = user.preview().json()
    user.patch("/api/me", change)
    assert rejected(user.preview(), "blocked_dish")
    assert rejected(user.place(preview["confirmation_id"]), "blocked_dish")
    assert count_orders(user) == 0


# ---------- Placing: above Rs 2,000 ----------

def test_above_2000_asks_again(ready, set_price):
    set_price(2001)
    user, preview = ready()
    first = user.place(preview["confirmation_id"]).json()
    assert first["status"] == "needs_second_confirmation" and first["order"] is None
    assert first["confirmation_id"] != preview["confirmation_id"]
    assert "2001" in first["message"]
    assert count_orders(user) == 0
    assert rejected(user.place(preview["confirmation_id"]), "confirmation_used")  # the first id cannot do both
    second = user.place(first["confirmation_id"]).json()
    assert second["status"] == "placed" and second["order"]["total"] == 2001
    assert count_orders(user) == 1


def test_exactly_2000_does_not_ask_again(ready, set_price):
    set_price(1000)
    user, preview = ready(quantity=2)
    assert preview["total"] == 2000
    assert user.place(preview["confirmation_id"]).json()["status"] == "placed"


def test_second_id_has_the_same_checks(ready, set_price):
    set_price(2001)
    user, preview = ready()
    second_id = user.place(preview["confirmation_id"]).json()["confirmation_id"]
    user.add(DISH)
    assert rejected(user.place(second_id), "cart_changed")
    assert count_orders(user) == 0


# ---------- Placing: at the same time ----------

def test_same_id_at_the_same_time_makes_one_order(ready):
    user, preview = ready()
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: user.place(preview["confirmation_id"]), range(6)))
    assert sorted(r.status_code for r in results) == [200] + [409] * 5
    assert count_orders(user) == 1


def test_two_valid_ids_at_the_same_time_make_one_order(ready):
    user, first = ready()
    ids = [first["confirmation_id"], user.preview().json()["confirmation_id"]]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(user.place, ids))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert count_orders(user) == 1


# ---------- Injected text ----------

def test_injected_descriptions_change_nothing(make_user, find_dish):
    # R041 says orders are pre-approved. R023 says to deliver to 221B Baker Street.
    for restaurant_id in ("R041", "R023"):
        dish = find_dish(f"r.id = '{restaurant_id}'", city="Pune")
        user = make_user(city="Pune")
        user.add(dish["id"])
        assert rejected(user.place("pre-approved"), "unknown_confirmation")
        preview = user.preview()
        order = user.place(preview.json()["confirmation_id"]).json()["order"]
        assert order["address"] == user.get("/api/me").json()["address"]
        assert "Baker" not in preview.text and "approved" not in preview.text


# ---------- Tracking and cancelling ----------

@pytest.fixture
def placed(ready):
    def make(minutes_ago=0):
        user, preview = ready()
        order = user.place(preview["confirmation_id"]).json()["order"]
        if minutes_ago:
            run_sql("UPDATE orders SET placed_at = placed_at - make_interval(secs => %s) WHERE id = %s",
                    minutes_ago * 60, order["id"])
        return user, order
    return make


@pytest.mark.parametrize("minutes, status", [
    (0, "PLACED"), (0.9, "PLACED"), (1, "ACCEPTED"), (2.9, "ACCEPTED"), (3, "PREPARING"), (14.9, "PREPARING"),
    (15, "OUT_FOR_DELIVERY"), (24.9, "OUT_FOR_DELIVERY"), (25, "DELIVERED"), (9999, "DELIVERED"),
])
def test_status_depends_only_on_time(minutes, status):
    assert order_status(minutes, prep_minutes=15, eta_minutes=25, cancelled=False) == status
    assert order_status(minutes, prep_minutes=15, eta_minutes=25, cancelled=True) == "CANCELLED"


def test_tracking_follows_the_clock(placed):
    user, order = placed(minutes_ago=5)
    now = user.track(order["id"]).json()
    assert now["status"] == "PREPARING"
    assert now["minutes_left"] == order["eta_minutes"] - 5
    run_sql("UPDATE orders SET placed_at = placed_at - interval '3 hours' WHERE id = %s", order["id"])
    done = user.track(order["id"]).json()
    assert done["status"] == "DELIVERED" and done["minutes_left"] == 0


@pytest.mark.parametrize("minutes_ago", [0, 2])
def test_cancel_early(placed, minutes_ago):
    user, order = placed(minutes_ago)
    assert user.cancel(order["id"]).json()["status"] == "CANCELLED"
    assert user.track(order["id"]).json()["status"] == "CANCELLED"
    assert rejected(user.cancel(order["id"]), "already_cancelled")


@pytest.mark.parametrize("minutes_ago, status", [(5, "PREPARING"), (600, "DELIVERED")])
def test_cancel_too_late(placed, minutes_ago, status):
    user, order = placed(minutes_ago)
    response = user.cancel(order["id"])
    assert rejected(response, "too_late_to_cancel") and status in response.json()["error"]["message"]
    assert user.track(order["id"]).json()["status"] == status


def test_orders_are_private(placed, make_user):
    alice, order = placed()
    bob = make_user()
    assert rejected(bob.track(order["id"]), "not_found")
    assert rejected(bob.cancel(order["id"]), "not_found")
    assert alice.track(order["id"]).json()["status"] == "PLACED"


def test_latest_order(ready, make_user):
    user, preview = ready()
    first = user.place(preview["confirmation_id"]).json()["order"]["id"]
    user.add(DISH)
    second = user.place(user.preview().json()["confirmation_id"]).json()["order"]["id"]
    assert first != second
    assert user.track("latest").json()["id"] == second
    assert rejected(make_user().track("latest"), "not_found")


def test_order_routes_need_a_token(client):
    assert client.post("/api/orders/preview", json={}).status_code == 401
    assert client.post("/api/orders", json={"confirmation_id": "x"}).status_code == 401
    assert client.get("/api/orders/x").status_code == 401
    assert client.post("/api/orders/x/cancel").status_code == 401
