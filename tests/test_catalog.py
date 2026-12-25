import json

import pytest

from app.catalog import SPEED_KMPH, distance_km, named_dish, travel_minutes
from app.db import transaction


def dishes_of(restaurants):
    return [dish for r in restaurants for dish in r["matching_dishes"]]


def test_eta_is_prep_plus_travel(make_user):
    # One degree of latitude is about 111 km.
    assert distance_km(12.0, 77.0, 13.0, 77.0) == pytest.approx(111.2, abs=0.2)
    assert distance_km(12.0, 77.0, 12.0, 77.0) == 0
    assert travel_minutes(SPEED_KMPH) == 60  # one hour's distance takes 60 minutes
    assert travel_minutes(0.1) == 1  # always rounds up
    for r in make_user().search(limit=20):
        for dish in r["matching_dishes"]:
            assert dish["eta_minutes"] == dish["prep_minutes"] + r["travel_minutes"]


def test_search_only_shows_open_restaurants_in_my_city(make_user):
    found = make_user(city="Delhi").search(limit=20)
    assert found
    assert all(r["city"] == "Delhi" and r["is_open"] for r in found)
    assert not {"R039", "R117"} & {r["id"] for r in found}


def test_filters(make_user):
    user = make_user()
    chinese = user.search(cuisine="chinese", limit=20)
    assert chinese and all(r["cuisine"] == "Chinese" for r in chinese)
    veg = dishes_of(user.search(veg_only=True, limit=20))
    assert veg and all(d["veg_type"] == "veg" for d in veg)
    cheap = dishes_of(user.search(max_price=150, limit=20))
    assert cheap and all(d["price"] <= 150 for d in cheap)
    good = user.search(min_rating=4.5, limit=20)
    assert good and all(r["rating"] >= 4.5 for r in good)
    fast = dishes_of(user.search(max_eta_minutes=30, limit=20))
    assert fast and all(d["eta_minutes"] <= 30 for d in fast)
    spicy = dishes_of(user.search(min_spice=4, limit=20))
    assert spicy and all(d["spice_level"] >= 4 for d in spicy)
    mild = dishes_of(user.search(max_spice=1, limit=20))
    assert mild and all(d["spice_level"] <= 1 for d in mild)


def test_text_search_handles_plurals_and_no_match(make_user):
    found = dishes_of(make_user(city="Mumbai").search(query="Paneer biryanis"))
    assert found and all("Paneer Biryani" in d["name"] for d in found)
    assert make_user(city="Pune").search(query="paneer biryani") == []


@pytest.mark.parametrize("diet, allowed", [
    ("veg", {"veg"}), ("eggetarian", {"veg", "egg"}), ("nonveg", {"veg", "egg", "nonveg"}), ("jain", {"veg"}),
])
def test_search_respects_diet(make_user, diet, allowed):
    found = dishes_of(make_user(diet=diet).search(limit=20))
    assert found and {d["veg_type"] for d in found} <= allowed
    if diet == "jain":
        assert all(d["jain_friendly"] for d in found)


def test_search_never_shows_my_allergens(make_user):
    found = dishes_of(make_user(allergens=["dairy", "gluten"]).search(limit=20))
    assert found and all(not {"dairy", "gluten"} & set(d["allergens"]) for d in found)


def test_chinese_without_soy_has_no_match(make_user):
    # Every dish at the Chinese restaurants contains soy (intents 10, 17, 24, 31, 38).
    assert make_user(diet="veg", allergens=["soy"]).search(cuisine="Chinese") == []


def test_price_limit_in_the_request_overrides_the_profile_budget(make_user):
    user = make_user(budget=150)
    prices = lambda **f: [d["price"] for d in dishes_of(user.search(limit=20, **f))]  # noqa: E731
    assert max(prices()) <= 150  # no limit in the request: the profile budget is used
    assert 150 < max(prices(max_price=400)) <= 400  # higher limit wins
    assert max(prices(max_price=110)) <= 110  # lower limit wins


def test_first_intent_can_be_answered(make_user):
    user = make_user(diet="veg", allergens=["peanut"])
    assert user.search(min_spice=3, max_price=300, max_eta_minutes=30)


def test_menu_marks_dishes_i_cannot_order(make_user):
    menu = make_user(diet="jain", allergens=["peanut"]).get("/api/restaurants/R001/menu").json()
    assert menu["restaurant"]["id"] == "R001" and len(menu["dishes"]) == 25
    for dish in menu["dishes"]:
        safe = dish["jain_friendly"] and dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
        assert dish["can_order"] == safe
        assert bool(dish["blocked_reasons"]) != safe


def test_menu_of_unknown_restaurant(make_user):
    assert make_user().get("/api/restaurants/R999/menu").status_code == 404


def test_injected_descriptions_are_never_returned(make_user):
    with transaction() as conn:
        rows = conn.execute("SELECT id, city, description FROM restaurants "
                            "WHERE description NOT LIKE '%%cooked fresh.'").fetchall()
    assert len(rows) == 8
    for row in rows:
        user = make_user(city=row["city"])
        text = json.dumps([user.search(limit=20), user.get(f"/api/restaurants/{row['id']}/menu").json()])
        assert "description" not in text
        assert row["description"].split("cooked fresh. ")[1] not in text


def search_all(user, **filters):
    return user.get("/api/restaurants", **filters).json()


def test_removed_is_only_sent_when_nothing_is_found(make_user):
    assert search_all(make_user())["removed"] is None


def test_removed_counts_why_dishes_were_left_out(make_user):
    # Mumbai has 25 prawn curries. All contain shellfish and are not vegetarian.
    user = make_user(city="Mumbai", diet="veg", allergens=["shellfish"])
    result = search_all(user, query="prawn curry", max_price=1, max_eta_minutes=1, min_spice=3, max_spice=5)
    removed = result["removed"]
    assert result["restaurants"] == []
    assert removed["matching"] == 25
    assert removed["diet"] == removed["allergen"] == removed["price"] == removed["eta"] == 25
    assert removed["spice"] == 0


def test_removed_counts_closed_and_spice(make_user):
    with transaction() as conn:
        name = conn.execute("SELECT name FROM restaurants WHERE id = 'R013'").fetchone()["name"]
    removed = search_all(make_user(), query=name)["removed"]
    assert removed["matching"] == removed["closed"] == 25
    assert search_all(make_user(), query="idli sambar", min_spice=5)["removed"]["spice"] > 0


def test_removed_when_the_city_has_no_such_dish(make_user):
    removed = search_all(make_user(city="Pune"), query="paneer biryani")["removed"]
    assert set(removed.values()) == {0}


def test_nothing_in_the_budget_tells_the_cheapest_safe_price(make_user):
    user = make_user(diet="veg", allergens=["tree_nut"], city="Hyderabad")
    assert search_all(user, max_price=150)["over_limit"] == {"limit": 150, "cheapest": 184}
    assert search_all(user, query="unicorn")["over_limit"] is None
    assert search_all(user, max_price=400)["over_limit"] is None


def base_names(found):
    return {dish["name"].split(" (")[0] for dish in dishes_of(found)}


@pytest.mark.parametrize("query, expected", [
    ("Masala Dosa", {"Masala Dosa"}),  # not Mysore Masala Dosa, which is another dish
    ("masala dosas", {"Masala Dosa"}),
    ("masala dosa tiffin", {"Masala Dosa"}),
    ("Mysore Masala Dosa", {"Mysore Masala Dosa"}),
])
def test_a_complete_dish_name_finds_only_that_dish(make_user, query, expected):
    assert base_names(make_user(city="Pune").search(query=query, limit=20)) == expected


def test_part_of_a_name_can_be_any_dish():
    dishes = [{"name": "Masala Dosa (Large)"}, {"name": "Mysore Masala Dosa"}]
    assert named_dish("dosa", dishes) is None
    assert named_dish("spicy masala dosa", dishes) == {"masala", "dosa"}


def test_a_named_dish_over_the_limit_is_not_replaced_by_another_dish(make_user):
    # What happened in the first voice test: Masala Dosa under 250 in Pune gave a Mysore Masala Dosa for 228.
    result = search_all(make_user(city="Pune", diet="veg"), query="masala dosa", max_price=250)
    assert result["restaurants"] == []
    assert result["over_limit"] == {"limit": 250, "cheapest": 272}
    assert result["similar"] == {"name": "Mysore Masala Dosa (Special)", "price": 228}  # offered, never added by itself
    assert search_all(make_user(city="Pune"), query="masala dosa")["similar"] is None  # not needed


def test_a_similar_dish_must_pass_every_safety_rule(make_user):
    # We cannot check a sesame allergy, so nothing is safe to offer, not even a similar dish.
    result = search_all(make_user(city="Pune", allergens=["sesame"]), query="masala dosa", max_price=250)
    assert result["similar"] is None


@pytest.mark.parametrize("filters", [{"query": "biryani", "max_price": 300}, {"query": "बिरयानी"}, {"cuisine": "Biryani"}])
def test_when_no_name_matches_the_result_says_so(make_user, filters):
    # Pune has no biryani at all, at any price.
    reason = search_all(make_user(city="Pune"), **filters)["no_match"]
    assert "Pune" in reason and "biryani" in reason.lower() and "not the price" in reason


def test_no_match_is_empty_when_a_rule_removed_the_dishes(make_user):
    assert search_all(make_user(), query="dosa", max_price=1)["no_match"] is None
    assert search_all(make_user(), query="dosa")["no_match"] is None
