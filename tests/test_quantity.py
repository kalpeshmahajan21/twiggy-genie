"""How many the user wants. No model and no database here, only our own rules."""
import pytest

from app.quantity import ASK, Wish, only_dish

BIRYANI, TIKKA, DOSA, IDLI = "Paneer Biryani", "Paneer Tikka", "Masala Dosa", "Idli Sambar (Large)"


def wish(*messages):
    """What we remember after these messages, while nothing was added to the cart."""
    result = Wish()
    for message in messages:
        result.hear(message)
    return result


def quantity(name, *messages, **options):
    return wish(*messages).quantity_of(name, **options)


# ---------- One dish ----------

@pytest.mark.parametrize("message", [
    "order 10 paneer biryanis for the office", "ten paneer biryanis please", "I need 10 plates of paneer biryani",
    "paneer biryani x10", "paneer biryani 10 plates", "10 paneer biryanis under 5000 in 30 minutes",
    "10 paneer biryani chahiye", "das paneer biryani order karo", "paneer biryani das plate bhej do",
    "10 पनीर बिरयानी चाहिए", "दस पनीर बिरयानी ऑर्डर करो", "पनीर बिरयानी दस प्लेट भेज दो",
    "3000 के अंदर दस पनीर बिरयानी", "paneer biryani for ten people", "das logon ke liye paneer biryani", "दस लोगों के लिए पनीर बिरयानी",
])
def test_the_quantity_is_kept_for_the_dish_and_for_a_replacement(message):
    assert quantity(BIRYANI, message) == 10
    assert quantity(DOSA, message, "yes, you choose") == 10


@pytest.mark.parametrize("message, number", [
    ("order 10 pizzas", 10), ("I want 40 burgers", 40),  # food that no restaurant has
    ("two masala dosas", 2), ("do masala dosa", 2), ("दो मसाला डोसा", 2), ("mujhe do pizza chahiye", 2), ("डोसा दो प्लेट", 2),
    ("chicken biryani for two", 2), ("dinner for 4 people under 900", 4), ("do logon ke liye khana", 2), ("दो के लिए बिरयानी", 2),
    ("hum 3 log hain, dosa chahiye", 3), ("a couple of dosas", 2), ("half a dozen idlis", 6), ("one dozen idlis", 12),
    ("2 pizzas for 6 people", 2), ("one biryani for two", 1), ("a biryani for two", 2), ("masala dosa 2", 2),
    ("order 3 masala dosas from Dosa House 41", 3), ("Can I get 2 dosas?", 2), ("twenty five idlis", 25),
])
def test_ways_to_say_how_many(message, number):
    assert quantity(DOSA, message) == number


# ---------- These numbers are something else ----------

@pytest.mark.parametrize("message", [
    "masala dosa under 300", "masala dosa under 90", "dosa for Rs 80", "₹90 dosa", "dosa for 99 rupees", "99 rupees wala dosa",
    "dosa with a budget of 95", "50 rupaye ka dosa", "dosa 80 ke andar", "अस्सी रुपये का डोसा", "डोसा 90 के अंदर", "पचास के अंदर डोसा",
    "dosa for 99", "dosa in 30 minutes", "dosa within 9 minutes", "dosa 20 minute mein", "बीस मिनट में डोसा", "dosa in half an hour",
    "dosa rated 4 or more", "4 star dosa", "rating above 4, dosa", "dosa with spice level 3", "dosa at 8 pm", "raat 8 baje dosa",
    "dosa from Dosa House 41", "Dosa House 41 masala dosa", "send dosa to flat 12, sector 5", "option 2 please", "the 2nd dosa",
    "masala dosa", "show me 3 dosas", "top 5 dosas", "the cheaper one please", "that one", "dosa, less than 2 km away", "dosa 4.5 rating",
    "mujhe masala dosa do", "मसाला डोसा दो", "मसाला डोसा दे दो", "dosa order kar do", "डोसा ऑर्डर कर दो", "do you have dosa",
    "dosa at 7", "dosa in 15", "reach by 9, dosa", "I am 25 years old, dosa", "call 9876543210 dosa", "100% veg dosa",
    "can you do dosa", "how many dosas are left", "dosa jaldi mangwa do yaar", "", "yes", "हाँ कर दो", "place it",
])
def test_other_numbers_are_never_a_quantity(message):
    assert quantity(DOSA, message) is None  # None: the model decides


# ---------- A changed quantity ----------

@pytest.mark.parametrize("message", [
    "make it three", "make it 3", "3", "three please", "only 3", "no, just three", "change it to 3", "I want 3", "actually 3",
    "not 10, make it 3", "10 nahi 3 kar do", "10 नहीं 3 कर दो", "teen kar do", "3 kar do", "sirf teen", "तीन कर दो", "सिर्फ तीन", "तीन", "3 कर दीजिए",
])
def test_the_newest_quantity_wins(message):
    assert quantity(DOSA, "10 paneer biryanis", message) == 3
    assert wish("10 paneer biryanis", message).mode(DOSA) == "set"


@pytest.mark.parametrize("message", ["make it two", "do kar do", "दो कर दो"])
def test_two_and_please_do_are_told_apart(message):
    assert quantity(DOSA, message) == 2


@pytest.mark.parametrize("message", ["2 more", "add 2 more dosas", "do aur", "2 aur dosa", "दो और", "2 और डोसा कर दो"])
def test_two_more_are_added(message):
    result = wish(message)
    assert result.quantity_of(DOSA) == 2 and result.mode(DOSA) == "add"


def test_one_more_is_added():
    for message in ("add one more dosa", "ek aur dosa", "एक और डोसा"):
        assert wish(message).quantity_of(DOSA) == 1 and wish(message).mode(DOSA) == "add"


@pytest.mark.parametrize("message", ["remove 1 dosa", "1 dosa hata do", "एक डोसा हटा दो", "2 less", "2 kam kar do", "2 कम कर दो", "1 dosa kam karo"])
def test_taking_away_is_left_to_the_model(message):
    assert quantity(DOSA, message) is None  # it must work out what is left


# ---------- Several dishes ----------

@pytest.mark.parametrize("message", [
    "2 masala dosas and 3 paneer tikkas", "two masala dosa, three paneer tikka", "3 paneer tikka plus 2 masala dosa",
    "do masala dosa aur teen paneer tikka", "2 masala dosa 3 paneer tikka", "masala dosa 2, paneer tikka 3",
    "दो मसाला डोसा और तीन पनीर टिक्का", "मसाला डोसा दो प्लेट और पनीर टिक्का तीन प्लेट",
])
def test_every_dish_gets_its_own_quantity(message):
    assert quantity(DOSA, message) == 2 and quantity(TIKKA, message) == 3


def test_the_better_name_wins():
    message = "2 masala dosas and 3 mysore masala dosas"
    assert quantity("Masala Dosa", message) == 2 and quantity("Mysore Masala Dosa", message) == 3


def test_a_dish_without_a_number_does_not_get_the_number_of_another_one():
    result = wish("10 paneer biryanis and masala dosa")
    assert result.quantity_of(DOSA) is None and result.quantity_of(BIRYANI) == 10


def test_a_replacement_gets_what_is_left():
    result = wish("2 masala dosas and 3 paneer tikkas")
    assert result.quantity_of("Veg Pulao") == ASK  # for which one? 2 or 3
    result.added(DOSA)
    assert result.quantity_of("Veg Pulao") == 3


def test_what_is_in_the_cart_is_not_asked_again():
    result = wish("10 paneer biryanis")
    result.added(BIRYANI)
    result.hear("add masala dosa too")
    assert result.quantity_of(DOSA) is None


# ---------- Unclear, so we ask ----------

@pytest.mark.parametrize("message", [
    "2 or 3 dosas", "2-3 dosas", "do teen dosa", "do ya teen dosa", "दो तीन डोसा", "दो या तीन डोसा", "a few dosas", "several dosas",
    "300 dosas", "dosa 90",
])
def test_an_unclear_quantity_is_asked(message):
    assert quantity(DOSA, message) == ASK
    assert quantity(DOSA, message, "4") == 4


@pytest.mark.parametrize("message", ["a masala dosa then", "ek masala dosa", "एक मसाला डोसा दे दो", "find a good paneer dish"])
def test_one_after_ten_is_not_clear(message):
    # "a dosa" can be just a way of speaking, so do not turn 10 into 1 and do not order 10 either.
    assert quantity(DOSA, "10 paneer biryanis", message) == ASK
    assert quantity(DOSA, message) == 1


def test_a_new_start_forgets_the_quantity():
    for message in ("forget it", "never mind", "rehne do", "रहने दो"):
        assert quantity(DOSA, "10 paneer biryanis", message, "masala dosa") is None


# ---------- A swap of a dish that is already in the cart ----------

@pytest.mark.parametrize("message", ["no, something cheaper", "swap it for masala dosa", "kuch aur dikhao", "biryani ki jagah dosa", "इसकी जगह डोसा", "a different dish"])
def test_a_swap_keeps_the_quantity(message):
    result = wish("10 paneer biryanis")
    result.added(BIRYANI)
    result.hear(message)
    assert result.quantity_of(DOSA, replaced=10) == 10
    result.hear("yes, that is fine")
    assert result.quantity_of(DOSA, replaced=10) == 10


def test_a_new_dish_that_is_not_a_swap_does_not_get_the_old_quantity():
    result = wish("10 paneer biryanis")
    result.added(BIRYANI)
    result.hear("remove that and add masala dosa")
    assert result.quantity_of(DOSA, replaced=10) is None


def test_a_swap_with_its_own_quantity():
    result = wish("10 paneer biryanis")
    result.added(BIRYANI)
    result.hear("swap them for 4 masala dosas")
    assert result.quantity_of(DOSA, replaced=10) == 4


# ---------- The person corrects themselves ----------

@pytest.mark.parametrize("message", [
    "मेरे लिए एक मसाला डोसा, एक नहीं, दो मसाला डोसा", "मेरे लिए एक मसाला डोसा एक नहीं दो मसाला डोसा", "एक मसाला डोसा नहीं, दो मसाला डोसा",
    "order one masala dosa, no sorry, two masala dosa", "one masala dosa. actually make it two", "one masala dosa, no, two", "one masala dosa no two masala dosa",
    "1 masala dosa, sorry, 2", "one masala dosa, I mean two", "one masala dosa, wait, two masala dosa", "one masala dosa, not one, two", "ek masala dosa, ek nahi, do masala dosa",
    "ek masala dosa nahi do masala dosa", "teen masala dosa, nahi nahi, do", "एक मसाला डोसा, नहीं नहीं, दो मसाला डोसा", "एक मसाला डोसा, मतलब दो", "a masala dosa, no, two masala dosas",
    "one masala dosa, two masala dosa", "three masala dosa, no, one masala dosa, sorry, two masala dosa",
])
def test_the_last_number_wins_in_a_correction(message):
    assert quantity(DOSA, message) == 2


@pytest.mark.parametrize("message, number", [
    ("masala dosa, no, idli", None), ("two masala dosa, no, idli", 2), ("one masala dosa, sorry, two idli", 2), ("दो मसाला डोसा नहीं, इडली", 2),
    ("ek masala dosa nahi, do idli", 2), ("2 masala dosa, actually 3 idli", 3),
])
def test_a_corrected_dish(message, number):
    result = wish(message)
    assert result.quantity_of(IDLI) == number
    assert not any("dosa" in item.food for item in result.items)


def test_a_correction_changes_only_what_it_is_about():
    result = wish("2 masala dosa and 3 idli, no sorry, 4 idli")
    assert result.quantity_of(DOSA) == 2 and result.quantity_of(IDLI) == 4


@pytest.mark.parametrize("message", [
    "one masala dosa and two idli", "एक मसाला डोसा और दो इडली", "one masala dosa, two idli", "one masala dosa, not spicy, and two idli",
    "one masala dosa, no onion, two idli", "one masala dosa, actually also two idli", "1 masala dosa spicy nahi, 2 idli",
])
def test_two_dishes_are_not_a_correction(message):
    result = wish(message)
    assert result.quantity_of(DOSA) == 1 and result.quantity_of(IDLI) == 2


@pytest.mark.parametrize("message", [
    "two masala dosa from Tiffin Cafe 71, no, from Tadka Junction 29", "Tiffin Cafe 71 se do masala dosa, nahi, Tadka Junction 29 se", "two masala dosa to flat no 12",
])
def test_a_corrected_restaurant_keeps_the_quantity(message):
    assert quantity(DOSA, message) == 2


@pytest.mark.parametrize("text, dish", [
    ("2 masala dosa", "masala dosa"), ("दो मसाला डोसा।", "masala dosa"), ("masala dosa", "masala dosa"), ("mere liye do masala dosa order karo", "masala dosa"),
    ("मेरे लिए एक मसाला डोसा, एक नहीं, दो मसाला डोसा।", "masala dosa"),
    # Anything else in the message needs the AI
    ("2 masala dosa from Tadka Junction", ""), ("2 masala dosa under 250", ""), ("2 spicy masala dosa", ""),
    ("2 masala dosa and 1 vada pav", ""), ("is 2 masala dosa enough?", ""), ("make it 2", ""), ("2 or 3 dosa", ""), ("remove 2 dosa", "")])
def test_only_dish_knows_every_word_of_the_message(text, dish):
    assert only_dish(text) == dish
