"""What broke in the two recordings of 27 December, 13:41 and 13:50."""
import pytest

from app import leave_out, options
from app.hearing import without_small_talk
from app.hindi_food import to_english
from tests.test_chat import call, chat, no_ai, of_type, quantities, reply, script, tool_ends  # noqa: F401
from tests.test_choices import bill, pune  # noqa: F401
from tests.test_live_bugs import billed  # noqa: F401
from tests.test_live_speech import SITE, SPEECH, sarvam, token  # noqa: F401
from tests.test_orders import count_orders


def on_page(events):
    """The dish names of the newest list on the page, without a size."""
    lists = of_type(events, "dishes")
    return {dish["name"].split(" (")[0] for dish in lists[-1]["dishes"]} if lists else set()


# ---------- 1. Not this dish ----------

@pytest.mark.parametrize("text, foods, allergens", [
    ("गुलाब जामुन के अलावा और क्या है?", ["gulab jamun"], ""),
    ("Gulab jamun ke alawa kuch aur", ["gulab jamun"], ""),
    ("Anything except gulab jamun?", ["gulab jamun"], ""),
    ("something other than the gulab jamun", ["gulab jamun"], ""),
    ("not gulab jamun", ["gulab jamun"], ""),
    ("मुझे गुलाब जामुन पसंद नहीं है", ["gulab jamun"], ""),
    ("gulab jamun nahi chahiye", ["gulab jamun"], ""),
    ("I don't like gulab jamun", ["gulab jamun"], ""),
    ("gulab jamun aur rasmalai ke alawa", ["gulab jamun", "rasmalai"], ""),
    ("without peanut chikki", ["peanut chikki"], ""),  # the name of a dish, not only the allergen
    ("Something without peanuts", [], "peanut"),
    ("no nuts please", [], "peanut tree_nut"),
    ("बिना दूध के कुछ", [], "dairy"),
    ("kuch bina ande ke", [], "egg"),
    ("without milk, egg and gluten", [], "dairy egg gluten"),
    ("मूंगफली के बिना", [], "peanut"),
    ("No, gulab jamun", [], ""), ("no gulab jamun", [], ""), ("2 dosa, not 3", [], ""), ("masala dosa", [], ""), ("why not", [], ""),
])
def test_what_the_user_does_not_want(text, foods, allergens):
    out = leave_out.read(text)
    assert sorted(out.foods, key=sorted) == sorted((set(food.split()) for food in foods), key=sorted)
    assert out.allergens == set(allergens.split())


@pytest.mark.parametrize("text", ["गुलाब जामुन के अलावा और क्या है?", "Something other than gulab jamun?", "gulab jamun pasand nahi hai", "गुलाब जामुन नहीं चाहिए"])
@pytest.mark.parametrize("before", ["", "gulab jamun", "कुछ मीठा खाना है"])
def test_not_gulab_jamun_shows_and_names_every_other_kind(pune, text, before):
    user, say, asked = pune
    if before:
        say(before)
    events = say(text)
    assert asked == [] and quantities(user) == {}
    assert on_page(events) == {"Rasmalai", "Fruit Custard", "Peanut Chikki"}
    for name in on_page(events):
        assert name in reply(events)
    assert "gulab" not in reply(events).lower() and "₹100" in reply(events) and reply(events).count("?") == 1


def test_the_answer_in_hindi(pune):
    assert reply(pune[1]("गुलाब जामुन के अलावा और क्या है?")).endswith("₹100 से। कौन सा?")


def test_a_part_of_a_kind_can_be_left_out(pune):
    assert on_page(pune[1]("dosa but not Mysore masala dosa")) == {"Masala Dosa"}


def test_a_dish_that_is_in_the_cart_is_not_only_hidden(billed):
    user, say, asked = billed
    say("mysore masala dosa nahi chahiye")
    assert len(asked) == 1  # the model takes it out of the cart, as before


@pytest.mark.parametrize("text", ["Something without peanuts", "something sweet without peanuts", "bina mungfali ke kuch", "without peanuts, something crunchy and nice"])
def test_without_an_allergen_uses_the_allergen_data(chat, no_ai, text):
    no_ai()
    user, say = chat(city="Pune", diet="nonveg")
    shown = on_page(say(text))
    assert shown and not shown & {"Peanut Chikki", "Kung Pao Chicken"}
    assert user.get("/api/me").json()["allergens"] == []


def test_only_for_this_wish(chat, script):
    script()
    _, say = chat(city="Pune", diet="veg")
    say("something sweet without peanuts")
    assert "Peanut Chikki" in on_page(say("something sweet"))


def test_the_model_does_not_get_the_dish_either(chat, script):
    seen = script([call("search_restaurants", cuisine="Desserts")], "Here you go.")
    _, say = chat(city="Pune", diet="veg")
    events = say("Except gulab jamun, what would my grandmother love?")
    assert "Gulab Jamun" not in on_page(events) and on_page(events)
    assert "Rasmalai" in str(seen[1]["contents"]) and "Gulab Jamun" not in str(seen[1]["contents"])


@pytest.mark.parametrize("text", ["Non-veg", "something non veg", "नॉन वेज", "kuch nonveg dikhao"])
def test_non_veg_means_non_veg(chat, no_ai, text):
    no_ai()
    _, say = chat(city="Pune", diet="nonveg")
    lists = of_type(say(text), "dishes")
    assert lists[-1]["dishes"] and {dish["veg_type"] for dish in lists[-1]["dishes"]} == {"nonveg"}


def test_non_veg_never_beats_the_profile(chat, no_ai):
    no_ai()
    _, say = chat(city="Pune", diet="veg")
    events = say("Non-veg")
    assert on_page(events) == set() and "fits your diet" in reply(events)


@pytest.mark.parametrize("text", ["no non-veg please", "non veg nahi", "without non-veg", "Is it non-veg?"])
def test_no_non_veg_is_not_a_wish_for_it(text):
    assert not leave_out.read(text).only_nonveg


# ---------- 2. Thank you ----------

@pytest.mark.parametrize("before, text, answer", [
    ("mysore masala dosa", "Okay, thank you.", "Enjoy your meal!"),
    ("mysore masala dosa", "शुक्रिया", "शुक्रिया! खाने का मज़ा लीजिए।"),
    ("mujhe mysore masala dosa chahiye", "shukriya", "Shukriya! Khaane ka mazaa lijiye."),
])
def test_thank_you_does_not_sound_like_a_greeting(pune, before, text, answer):
    _, say, asked = pune
    say(before)
    say("you choose")
    say("yes")
    assert reply(say(text)) == answer and asked == []


# ---------- 4. "Add it" is heard as "edit" ----------

ADD_IT = ["Okay, edit.", "Edit", "at it", "add it", "Okay, add it.", "No no no, I said add it", "No, I said edit", "yes at it please"]


@pytest.mark.parametrize("text", ADD_IT)
def test_after_an_offer_edit_means_add_it(pune, text):
    user, say, asked = pune
    say("Mysore masala dosa")
    assert "?" in reply(say("tell me the best one"))
    events = say(text)
    assert asked == [] and bill(events)[1] == 272 and count_orders(user) == 0


@pytest.mark.parametrize("text", [*ADD_IT, "so yes, but edit"])
def test_after_a_bill_edit_never_orders(billed, text):
    user, say, _ = billed
    say(text)
    assert count_orders(user) == 0


@pytest.mark.parametrize("text", ["no", "don't add it", "do not add it", "add it? no", "edit my address"])
def test_a_no_after_an_offer_adds_nothing(pune, text):
    user, say, _ = pune
    say("Mysore masala dosa")
    say("tell me the best one")
    say(text)
    assert quantities(user) == {}


# ---------- 5. Needs no model ----------

@pytest.mark.parametrize("text", ["तो एक काम करो, जो सबसे अच्छा वाला है वो order कर दो", "so order the best one", "Okay so, order the best one", "अच्छा तो सबसे अच्छा वाला order कर दो"])
def test_a_small_word_at_the_start_changes_nothing(pune, text):
    _, say, asked = pune
    say("Mysore masala dosa")
    assert bill(say(text))[1] == 272 and asked == []


def test_so_yes_is_still_no_clear_yes_for_a_bill(billed):
    user, say, _ = billed
    say("so yes")
    assert count_orders(user) == 0


def test_only_the_start_is_ignored():
    assert without_small_talk("तो डोसा") == "डोसा"
    assert without_small_talk("make it so") == "make it so"


@pytest.mark.parametrize("text", ["food custard", "Food custard please", "फूड कस्टर्ड"])
def test_food_custard_is_fruit_custard(pune, text):
    _, say, asked = pune
    assert "fruit custard" in to_english(text).lower()
    assert on_page(say(text)) == {"Fruit Custard"} and asked == []


@pytest.mark.parametrize("text", ["मिठाई", "कुछ मिठाई चाहिए", "mithai dikhao"])
def test_mithai_is_a_dessert(text):
    assert options.cuisine_of(text) == "Desserts"


@pytest.mark.parametrize("text", ["Something spicy", "I want something spicy", "कुछ तीखा खाना है", "kuch teekha", "something spicy under 300"])
def test_something_spicy_comes_from_our_data(pune, text):
    _, say, asked = pune
    events = say(text)
    assert asked == [] and on_page(events) and reply(events).count("?") == 1
    assert not on_page(events) & {"Idli Sambar", "Medu Vada", "Rava Upma", "Jeera Rice", "Dal Makhani", "Gulab Jamun"}


@pytest.mark.parametrize("text", ["Is it spicy?", "not spicy", "something not too spicy", "teekha hai kya?", "less spicy"])
def test_a_question_about_spice_is_not_a_search(text):
    assert options.look(text) is None


# ---------- Part C: where the time goes ----------

def test_every_answer_says_how_long_each_step_took(pune, server):
    user, say, _ = pune
    header = user.get("/api/me").headers["server-timing"]
    assert "database;dur=" in header and "all;dur=" in header and "-" not in header
    steps = say("mysore masala dosa")[-1]["timing"]
    assert {"database", "database_calls", "tools", "all"} <= set(steps) and "model" not in steps
    assert all(isinstance(value, int) for value in steps.values()) and steps["all"] >= steps["tools"]


def test_the_browser_may_read_the_times(server):
    import httpx2
    answer = httpx2.get(server + "/api/me", headers={"Origin": "http://localhost:3000"})
    assert "server-timing" in answer.headers["access-control-expose-headers"].lower() and "server-timing" in answer.headers


def test_the_live_words_say_how_long_the_reading_took(client, make_user, sarvam):
    sarvam("do masala", "दो मसाला डोसा")
    with client.websocket_connect("/api/voice/live", headers=SITE) as socket:
        socket.send_json({"token": token(make_user())})
        socket.send_bytes(SPEECH)
        socket.send_json({"end": True})
        while (answer := socket.receive_json())["type"] != "heard":
            pass
    assert "reading" in answer["timing"]
