"""What broke in the two recordings of 27 December, 13:41 and 13:50."""
import base64
import json
from pathlib import Path

import httpx2
import pytest

from app import chat_rules, chat_store, db, leave_out, no_ai as without_model, options, shortcuts, speech, spoken, thanks, users
from app.complete import is_complete
from app.db import transaction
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


# ---------- Part C: faster ----------

EXAMPLES = json.loads((Path(__file__).parent / "spoken_examples.json").read_text("utf8"))  # web/tests/round7.test.js reads the same file


@pytest.mark.parametrize("answer, first", EXAMPLES)
def test_the_server_knows_the_first_words_that_the_browser_will_ask_for(answer, first):
    assert spoken.first_part(answer) == first


@pytest.mark.parametrize("answer", ["Your bill from Chaat Hub 1:\n2 x Dosa: ₹80", "Great choice for you, my friend 😊. Which one?", ""])
def test_the_server_starts_no_sound_if_it_is_not_sure(answer):
    assert spoken.first_part(answer) is None  # the browser knows how many "Chaat Hub" are on the page, we do not


def test_our_code_says_only_sentences_that_the_browser_has_ready():
    fixed = [text for answers in thanks.ANSWERS.values() for text in answers.values()] + list(chat_rules.AGAIN.values())
    fixed += [without_model.WORDS[language]["too_slow"] for language in without_model.WORDS]
    fixed += [spoken.first_part(chat_rules.PLACED_WORDS[language].format(eta=20)) for language in chat_rules.PLACED_WORDS]
    assert set(fixed) <= set(spoken.READY.values())


@pytest.fixture
def voice(monkeypatch):
    """A pretend Sarvam that speaks. Returns the texts that it was asked for."""
    asked = []

    def reply(request):
        asked.append(json.loads(request.content)["text"])
        return httpx2.Response(200, json={"audios": [base64.b64encode(b"sound of " + asked[-1].encode()).decode()]})
    monkeypatch.setenv("SARVAM_API_KEY", "fake")
    monkeypatch.setattr(speech, "TRANSPORT", httpx2.MockTransport(reply))
    return asked


def letters(user):
    with transaction() as conn:
        row = conn.execute("SELECT letters FROM voice_usage WHERE user_id = %s", (users.user_from_token(token(user))["id"],)).fetchone()
    return row["letters"] if row else 0


def ask_aloud(user, server, text, voice=True):
    with httpx2.stream("POST", server + "/api/chat", json={"message": text, "voice": voice}, headers=user.headers, timeout=30) as answer:
        return [json.loads(line[6:]) for line in answer.iter_lines() if line.startswith("data: ")]


def test_the_sound_is_started_with_the_text_and_paid_once(pune, server, voice):
    user = pune[0]
    text = "".join(event["text"] for event in ask_aloud(user, server, "something spicy") if event["type"] == "text")
    first = spoken.first_part(text)
    sound = httpx2.post(server + "/api/voice/speak", json={"text": first}, headers=user.headers, timeout=30)
    assert sound.content == b"sound of " + first.encode() and voice == [first] and letters(user) == len(first)
    httpx2.post(server + "/api/voice/speak", json={"text": first}, headers=user.headers, timeout=30)
    assert voice == [first, first] and letters(user) == 2 * len(first)  # collected once. After that it is a new sound


def test_no_sound_is_started_for_a_typed_message_or_a_ready_sentence(pune, server, voice):
    user = pune[0]
    ask_aloud(user, server, "hey genie")
    ask_aloud(user, server, "something spicy", voice=False)
    assert voice == [] and letters(user) == 0


def test_nobody_gets_the_sound_of_another_user(pune, server, voice, make_user):
    user = pune[0]
    text = "".join(event["text"] for event in ask_aloud(user, server, "something spicy") if event["type"] == "text")
    first, other = spoken.first_part(text), make_user()
    httpx2.post(server + "/api/voice/speak", json={"text": first}, headers=other.headers, timeout=30)
    assert voice == [first, first] and letters(other) == len(first)


def test_a_started_sound_respects_the_daily_limit(pune, server, voice, monkeypatch):
    monkeypatch.setattr(speech, "LETTERS_PER_DAY", 10)
    user = pune[0]
    httpx2.post(server + "/api/voice/speak", json={"text": "nine more"}, headers=user.headers, timeout=30)
    assert ask_aloud(user, server, "something spicy")[-1]["type"] == "done"
    assert voice == ["nine more"] and letters(user) == 9


def test_the_connection_to_the_voice_stays_open(pune, server, voice, monkeypatch):
    made = []
    real = httpx2.AsyncClient
    monkeypatch.setattr(speech.httpx2, "AsyncClient", lambda **options: made.append(1) or real(**options))
    for text in ("one", "two", "three"):
        assert httpx2.post(server + "/api/voice/speak", json={"text": text}, headers=pune[0].headers, timeout=30).status_code == 200
    assert len(made) <= 1


def test_the_browser_hears_when_the_model_starts(chat, script):
    script([call("view_cart")], "A fine day.")
    kinds = [event["type"] for event in chat()[1]("tell me a story")]
    assert kinds.count("model") == 1 and kinds.index("model") < kinds.index("tool_start")


def test_an_answer_of_our_code_says_nothing_about_the_model(pune):
    assert not of_type(pune[1]("something spicy"), "model")


@pytest.mark.parametrize("text", [
    "Something spicy", "Something without peanuts.", "गुलाब जामुन के अलावा और क्या है?", "masala dosa", "I want a masala dosa.", "2 masala dosa",
    "The first one", "the best one", "पहला वाला", "Thank you!", "Hey Genie", "शुक्रिया",
])
def test_a_complete_sentence_needs_only_a_short_pause(text):
    assert is_complete(text)


@pytest.mark.parametrize("text", [
    "", "yes", "Yes, please order.", "yes, the first one", "हाँ", "हाँ कर दो", "okay", "add it", "Yes, something spicy",  # a yes may go on: "yes, but ..."
    "masala dosa and", "मसाला डोसा और", "Something spicy, तो", "masala dosa uh", "masala dosa 2", "मसाला डोसा दो", "masala dosa two",
    "Something without", "Something spicy under", "Something spicy but", "masala dosa from",
    "What goes well with butter chicken for two people?", "plan a party for my team",  # this needs the model
])
def test_every_other_sentence_keeps_the_long_pause(text):
    assert not is_complete(text)


def test_the_browser_hears_that_a_sentence_is_complete(client, make_user, sarvam):
    for words, complete in (("something spicy", True), ("yes", False)):
        sarvam(words, words)
        with client.websocket_connect("/api/voice/live", headers=SITE) as socket:
            socket.send_json({"token": token(make_user())})
            socket.send_bytes(SPEECH)
            assert socket.receive_json() == {"type": "partial", "text": words, "complete": complete}
            socket.send_json({"end": True})
            socket.receive_json()


def test_one_sentence_needs_fewer_database_calls(pune):
    pune[1]("masala dosa")
    assert pune[1]("something spicy")[-1]["timing"]["database_calls"] <= 13  # it was 18


def test_the_rows_that_one_message_remembers_are_new_after_every_save(pune):
    user = {**users.user_from_token(token(pune[0])), "chat_id": None}
    with transaction() as conn:
        user["chat_id"] = conn.execute("INSERT INTO chats (user_id) VALUES (%s) RETURNING id", (user["id"],)).fetchone()["id"]
    with chat_store.one_message():
        chat_store.save(user, ("user", [{"text": "one"}]))
        assert [row["parts"][0]["text"] for row in chat_store.newest_rows(user, 5)] == ["one"]
        chat_store.save(user, ("model", [{"text": "two"}]))
        assert [row["parts"][0]["text"] for row in chat_store.newest_rows(user, 5)] == ["one", "two"]
        assert [row["parts"][0]["text"] for row in chat_store.newest_rows(user, 1)] == ["two"]


def test_a_connection_is_only_tested_after_a_pause(monkeypatch):
    tested, clock = [], [1000.0]
    monkeypatch.setattr(db.ConnectionPool, "check_connection", staticmethod(lambda conn: tested.append(1)))
    monkeypatch.setattr(db.time, "monotonic", lambda: clock[0])

    class Connection:
        pass
    conn = Connection()
    for seconds, expected in ((0, 1), (5, 1), (5, 1), (60, 2)):  # Neon closes connections, but not within seconds
        clock[0] += seconds
        db.check(conn)
        assert len(tested) == expected


# ---------- Part D: "Hey Genie" in the chat ----------

@pytest.mark.parametrize("text", ["Yo Genie", "Look Genie", "Listen, Genie", "Suno Genie", "Okay Genie", "Namaste Genie", "Arre Genie", "सुनो जिनी", "अरे जिनी", "Genie, are you there?", "Hey Genie, are you there?"])
def test_more_ways_to_call_her_are_answered_without_the_model(pune, text):
    language = "Hindi in Devanagari script" if not text.isascii() else "Hinglish" if text.startswith(("Suno", "Arre")) else "English"
    assert reply(pune[1](text)) == thanks.ANSWERS[language]["hello"]


@pytest.mark.parametrize("text, answer", [
    ("How are you, Genie?", "I am great! What are you craving?"), ("how are you", "I am great! What are you craving?"), ("Hey Genie, how are you?", "I am great! What are you craving?"),
    ("Kaisi ho Genie?", "Main badhiya hoon! Aaj kya khaane ka mann hai?"), ("जिनी, कैसी हो?", "मैं बढ़िया हूँ! आज क्या खाने का मन है?"),
])
def test_how_are_you(pune, text, answer):
    assert reply(pune[1](text)) == answer


@pytest.mark.parametrize("text", ["how are you and what is in my cart", "look", "listen", "okay", "yo", "how are your dosas"])
def test_other_words_are_no_greeting(text):
    assert thanks.kind(text) not in ("hello", "fine")


@pytest.mark.parametrize("text", ["Look Genie, 2 masala dosa", "Suno Genie 2 masala dosa", "Yo Genie, 2 masala dosa"])
def test_the_words_before_her_name_do_not_change_an_order(text):
    from app.hearing import without_name
    assert without_name(text) == "2 masala dosa"


@pytest.mark.parametrize("text", ["How are you, Genie?", "Suno Genie", "Genie, are you there?"])
def test_a_greeting_never_says_yes_to_a_bill(billed, text):
    user, say, _ = billed
    assert "?" in reply(say(text))
    assert count_orders(user) == 0


# ---------- "make it two" with an empty cart (eval run 13) ----------

@pytest.mark.parametrize("text, answer", [
    ("make it two", "Your cart is empty right now. What would you like to order?"),
    ("do kar do", "Aapka cart abhi khaali hai. Aap kya order karna chahenge?"),
    ("दो कर दो", "आपका cart अभी खाली है। आप क्या order करना चाहेंगे?"),
])
def test_a_change_of_an_empty_cart_asks_what_to_order(pune, text, answer):
    assert reply(pune[1](text)) == answer


@pytest.mark.parametrize("text", ["make it two masala dosa", "make it two and spicy", "make it cheaper", "yes", "2"])
def test_every_other_wish_is_no_empty_change(text):
    assert not shortcuts.only_a_number(text)


def test_with_dishes_on_the_screen_a_number_is_about_them(pune):
    pune[1]("something spicy")
    assert "cart is empty" not in reply(pune[1]("make it two"))


def test_a_number_can_be_the_answer_to_her_question(pune, monkeypatch):
    monkeypatch.setattr(chat_store, "last_reply", lambda user: "For how many people?")
    assert "cart is empty" not in reply(pune[1]("make it two"))
