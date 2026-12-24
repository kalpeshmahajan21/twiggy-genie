import pytest

from app.safety import blocked_reasons, clean_allergens


@pytest.mark.parametrize("said, meant", [
    ("Peanuts", ["peanut"]), ("milk", ["dairy"]), ("Wheat", ["gluten"]), ("EGGS", ["egg"]),
    ("prawn", ["shellfish"]), ("Prawns", ["shellfish"]), ("shrimps", ["shellfish"]),
    ("nuts", ["peanut", "tree_nut"]), ("Nut", ["peanut", "tree_nut"]), ("tree nuts", ["tree_nut"]),
    ("Tree-Nut", ["tree_nut"]), ("cashews", ["tree_nut"]), ("soya", ["soy"]), (" dairy ", ["dairy"]),
    ("shellfish", ["shellfish"]), ("glutens", ["gluten"]),
])
def test_allergen_words(said, meant):
    assert clean_allergens([said]) == meant


def test_unknown_allergen_blocks_with_a_clear_reason():
    assert clean_allergens(["Mustard"]) == ["mustard"]
    dish = {"name": "Plain Rice", "veg_type": "veg", "jain_friendly": True, "allergens": []}
    [reason] = blocked_reasons({"diet": "nonveg", "allergens": ["mustard"]}, dish)
    assert "mustard" in reason and "shellfish" in reason  # names the word and what we can check
