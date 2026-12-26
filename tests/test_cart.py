from concurrent.futures import ThreadPoolExecutor

import pytest

from app.db import transaction
from tests.conftest import error_code


def test_add_and_view(make_user):
    user = make_user()
    cart = user.add("D0001", quantity=2).json()
    assert cart == user.cart()
    assert cart["restaurant"]["id"] == "R001"
    assert [(i["dish_id"], i["quantity"], i["line_total"]) for i in cart["items"]] == [("D0001", 2, 686)]
    assert (cart["item_total"], cart["delivery_fee"], cart["tax"], cart["total"]) == (686, 0, 0, 686)
    assert cart["eta_minutes"] == 10 + cart["restaurant"]["travel_minutes"]


def test_empty_cart(make_user):
    cart = make_user().cart()
    assert cart["items"] == [] and cart["total"] == 0 and cart["restaurant"] is None


def test_quantity_can_be_added_set_and_removed(make_user):
    user = make_user()
    user.add("D0001")
    assert user.add("D0001").json()["items"][0]["quantity"] == 2
    assert user.add("D0001", quantity=5, mode="set").json()["items"][0]["quantity"] == 5
    empty = user.add("D0001", quantity=0, mode="set").json()
    assert empty["items"] == [] and empty["restaurant"] is None


@pytest.mark.parametrize("body", [{"quantity": 0}, {"quantity": -1}, {"quantity": 100}, {"quantity": -1, "mode": "set"}])
def test_bad_quantities_are_rejected(make_user, body):
    user = make_user()
    assert user.add("D0001", **body).status_code == 422
    assert user.cart()["items"] == []


def test_adding_cannot_pass_the_quantity_limit(make_user):
    user = make_user()
    user.add("D0001", quantity=99)
    assert error_code(user.add("D0001")) == "quantity_too_large"
    assert user.cart()["items"][0]["quantity"] == 99


def test_unknown_dish(make_user):
    assert make_user().add("D9999").status_code == 404


@pytest.mark.parametrize("asked", ["peanut", "Peanuts", " groundnut ", "nuts"])
def test_allergen_dish_is_blocked(make_user, find_dish, asked):
    dish = find_dish("'peanut' = ANY(d.allergens) AND d.veg_type = 'veg'")
    user = make_user(allergens=[asked])
    assert error_code(user.add(dish["id"])) == "blocked_dish"
    assert user.cart()["items"] == []


@pytest.mark.parametrize("diet, condition", [
    ("veg", "d.veg_type = 'egg'"),
    ("veg", "d.veg_type = 'nonveg'"),
    ("eggetarian", "d.veg_type = 'nonveg'"),
    ("jain", "d.veg_type = 'veg' AND NOT d.jain_friendly"),
    ("jain", "d.veg_type = 'nonveg'"),
])
def test_diet_is_enforced(make_user, find_dish, diet, condition):
    user = make_user(diet=diet)
    assert error_code(user.add(find_dish(condition)["id"])) == "blocked_dish"
    assert user.cart()["items"] == []


def test_unrecognised_allergen_blocks_instead_of_guessing(make_user):
    user = make_user(allergens=["mustard"])
    assert error_code(user.add("D0001")) == "blocked_dish"


def test_missing_allergen_data_blocks_only_people_with_allergies(make_user):
    with transaction() as conn:
        before = conn.execute("SELECT allergens FROM dishes WHERE id = 'D0002'").fetchone()["allergens"]
        conn.execute("UPDATE dishes SET allergens = NULL WHERE id = 'D0002'")
    try:
        assert error_code(make_user(allergens=["soy"]).add("D0002")) == "blocked_dish"
        assert make_user().add("D0002").status_code == 200
    finally:
        with transaction() as conn:
            conn.execute("UPDATE dishes SET allergens = %s WHERE id = 'D0002'", (before,))


def test_closed_restaurant_is_blocked(make_user, find_dish):
    dish = find_dish("true", is_open=False)
    assert error_code(make_user().add(dish["id"])) == "restaurant_closed"


def test_restaurant_in_another_city_is_blocked(make_user):
    assert error_code(make_user(city="Delhi").add("D0001")) == "too_far"


def test_one_restaurant_per_cart(make_user, find_dish):
    user = make_user()
    user.add("D0001")
    other = find_dish("d.restaurant_id <> 'R001'")
    assert error_code(user.add(other["id"])) == "different_restaurant"
    assert user.cart()["restaurant"]["id"] == "R001"
    cart = user.add(other["id"], replace_cart=True).json()
    assert [i["dish_id"] for i in cart["items"]] == [other["id"]]


def test_a_blocked_dish_does_not_empty_the_cart(make_user, find_dish):
    user = make_user(diet="veg")
    user.add("D0001")
    bad = find_dish("d.veg_type = 'nonveg' AND d.restaurant_id <> 'R001'")
    assert error_code(user.add(bad["id"], replace_cart=True)) == "blocked_dish"
    assert [i["dish_id"] for i in user.cart()["items"]] == ["D0001"]


def test_carts_are_private(make_user):
    alice, bob = make_user(), make_user()
    alice.add("D0001")
    assert bob.cart()["items"] == []
    bob.add("D0001", quantity=3)
    assert alice.cart()["items"][0]["quantity"] == 1


def test_adds_at_the_same_time_are_all_counted(make_user):
    user = make_user()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: user.add("D0001"), range(8)))
    assert user.cart()["items"][0]["quantity"] == 8


def test_bhel_puri_counts_as_gluten(make_user, find_dish):
    dish = find_dish("d.name LIKE 'Bhel Puri%%'")
    assert error_code(make_user(allergens=["gluten"]).add(dish["id"])) == "blocked_dish"
    assert make_user().add(dish["id"]).status_code == 200


def test_fish_allergy_blocks_fish_but_not_everything(make_user, find_dish):
    fish = find_dish("d.name LIKE 'Fish Fry%%'", city="Mumbai")
    prawn = find_dish("d.name LIKE 'Prawn Curry%%'", city="Mumbai")
    idli = find_dish("d.name LIKE 'Idli Sambar%%'", city="Mumbai")
    user = make_user(allergens=["Fish"], city="Mumbai")
    assert error_code(user.add(fish["id"])) == "blocked_dish"
    assert user.add(idli["id"]).status_code == 200
    seafood = make_user(allergens=["seafood"], city="Mumbai")
    assert error_code(seafood.add(fish["id"])) == error_code(seafood.add(prawn["id"])) == "blocked_dish"


def test_menu_shows_the_corrected_allergens(make_user, find_dish):
    dish = find_dish("d.name LIKE 'Bhel Puri%%'")
    menu = make_user().get(f"/api/restaurants/{dish['restaurant_id']}/menu").json()
    assert next(d for d in menu["dishes"] if d["id"] == dish["id"])["allergens"] == ["gluten", "peanut"]


def test_replace_cart_always_empties_the_cart_first(make_user, find_dish):
    user = make_user()
    user.add("D0001", quantity=3)
    assert [(i["dish_id"], i["quantity"]) for i in user.add("D0001", replace_cart=True).json()["items"]] == [("D0001", 1)]
    second = find_dish("d.restaurant_id = 'R001' AND d.id <> 'D0001'")
    assert [i["dish_id"] for i in user.add(second["id"], replace_cart=True).json()["items"]] == [second["id"]]


def test_a_refused_dish_does_not_empty_the_cart(make_user):
    user = make_user()
    user.add("D0001", quantity=3)
    assert user.add("D9999", replace_cart=True).status_code == 404
    assert user.cart()["items"][0]["quantity"] == 3


def test_the_bill_has_the_rating_of_each_dish(make_user, find_dish):
    user = make_user()
    user.add("D0001")
    assert [item["rating"] for item in user.cart()["items"]] == [float(find_dish("d.id = 'D0001'")["rating"])]
