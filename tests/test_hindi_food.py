"""Dish names in Hindi letters. The dataset has only English letters."""
import re

import pytest

from app.db import transaction
from app.hindi_food import FOOD, to_english
from app.models import SearchFilters


@pytest.mark.parametrize("hindi, english", [
    ("मसाला डोसा", "masala dosa"), ("मसाला दोसा", "masala dosa"), ("चिकन बिरयानी", "chicken biryani"),
    ("कढ़ाई पनीर", "kadai paneer"), ("इडली सांभर", "idli sambar"), ("वेज कोल्हापुरी", "veg कोल्हापुरी"),
    ("गुलाब जामुन", "gulab jamun"), ("तड़का जंक्शन 29", "tadka junction 29"), ("Masala Dosa", "Masala Dosa"),
])
def test_dish_names_become_english(hindi, english):
    assert to_english(hindi) == english


def test_two_ways_to_store_the_same_letter_are_equal():
    assert to_english("कढ़ाई") == to_english("कढ\u093cाई") == "kadai"


def test_every_word_of_the_dataset_is_known(database):
    with transaction() as conn:
        rows = conn.execute("SELECT name FROM dishes UNION SELECT name FROM restaurants UNION SELECT cuisine FROM restaurants").fetchall()
    names = [row["name"] for row in rows]
    words = {word for name in names for word in re.findall(r"[a-z]+", name.lower())}
    assert words - set(FOOD) - {"co"} == set()


def test_every_search_understands_hindi():
    assert SearchFilters(query="मसाला डोसा").query == "masala dosa"


def test_the_sign_at_the_end_of_a_hindi_sentence_is_not_part_of_the_word():
    assert to_english("दो मसाला डोसा।") == "दो masala dosa।"


@pytest.mark.parametrize("heard, meant", [
    ("paneer tika", "paneer tikka"), ("Chicken Biriyani", "Chicken biryani"), ("briyani", "biryani"), ("masala dossa", "masala dosa"),
    ("idly", "idli"), ("panneer", "paneer"), ("gulab jamoon", "gulab jamun"),
])
def test_other_english_spellings_of_our_food_words(heard, meant):
    """In the spoken evals "paneer tika" found 3 dishes, although the city had 25 with "Paneer Tikka"."""
    assert to_english(heard) == meant


def test_other_spellings_touch_only_whole_words():
    assert to_english("a tikatak video") == "a tikatak video"
