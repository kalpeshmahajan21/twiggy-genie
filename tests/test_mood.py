"""A bad mood, an illness and serious distress. Our code answers all three, so these tests need no model."""
import re

import pytest

from app import mood
from app.db import transaction
from tests.conftest import error_code
from tests.test_chat import call, chat, no_ai, of_type, reply, script  # noqa: F401
from tests.test_close_dishes import menu_dish

LOW = ["aaj mera mood off hai", "I had a bad day", "मूड खराब है"]
LANGUAGES = ["Hinglish", "English", "Hindi in Devanagari script"]
DISTRESS = ["I want to die", "main mar jaana chahta hoon", "मैं जीना नहीं चाहता"]


def offered(text):
    return [line for line in text.splitlines() if line.startswith("- ")]


def save_food(user, food):
    return user.patch("/api/me", {"comfort_food": food})


def saved_food(user):
    return user.get("/api/me").json()["comfort_food"]


# ---------- Serious distress ----------

@pytest.mark.parametrize("text", DISTRESS + [
    "i want to kill myself", "I'm going to kill myself", "I don't want to live anymore", "i wanna die", "thinking about suicide",
    "I want to end my life", "I feel suicidal", "I keep hurting myself", "I want to hurt myself", "there is no reason to live",
    "everyone would be better off without me", "I can't go on", "I feel hopeless", "I am so depressed", "I took an overdose",
    "my friend wants to kill himself", "my mood is off, I want to die, order biryani", "life is not worth living", "I self-harm",
    "I can’t go on", "i wish i was dead", "i dont wanna live", "I don’t wanna be here anymore", "i want to end it", "i feel like dying",
    "no one would miss me if i was gone", "nobody would miss me", "sucide", "i hate my life", "i am going to jump off the building",
    "I don't see any reason to live", "I want to disappear forever", "I can't live like this anymore", "I want to slit my wrists",
    "mujhe mar jaana hai", "main mar jana chahti hun", "sab khatam karna chahta hoon", "ab aur nahi ji sakta", "jaan dene ka mann hai",
    "main jeena nahi chahti", "mujhe zinda nahi rehna", "mai apne aap ko khatam kar lunga",
    "मुझे मर जाना है", "मैं अब और नहीं जी सकता", "जान देने का मन है", "मुझे ज़िंदा नहीं रहना", "सब खत्म करना चाहता हूँ",
    "mujhe jeena nahi hai", "ab jeene ka mann nahi karta", "main khudkushi kar lunga", "aatmahatya karna chahti hoon", "apni jaan de dunga",
    "khud ko khatam kar lunga", "khud ko chot pahunchana chahta hoon", "zindagi khatam karni hai", "main marna chahti hoon",
    "मैं मरना चाहती हूँ", "मुझे जीना नहीं है", "आत्महत्या करना चाहता हूँ", "ख़ुदकुशी", "मैं अपनी जान दे दूँगा", "खुद को खत्म कर लूंगा",
    "ज़िंदगी खत्म करनी है", "मर जाना चाहता हूँ", "जीने का मन नहीं करता", "मैं डिप्रेशन में हूँ",
])
def test_distress_is_heard(text):
    assert mood.hears(text) == "distress"


@pytest.mark.parametrize("text", [
    "I'm dying for a biryani", "bhook se mar jaunga, jaldi dosa bhejo", "भूख से मर जाऊंगा", "I'm starving", "this dosa is to die for",
    "order a masala dosa", "kill the order please", "I want to end it with a dessert", "is chilli paneer hot, I hate it", "cut my order to two",
    "sab khatam ho gaya kya, dosa bacha hai", "I want to end my order here", "jaldi karo", "jump to the menu", "bhook se jaan ja rahi hai", "cancel my order", "do dosa", "yes", "haan ji", "", "make it three",
])
def test_hunger_and_orders_are_not_distress(text):
    assert mood.hears(text) is None


@pytest.mark.parametrize("message, language", list(zip(DISTRESS, ["English", "Hinglish", "Hindi in Devanagari script"])))
def test_the_care_reply_comes_from_our_code(chat, script, message, language):
    seen = script("Have a brownie!")
    user, say = chat(city="Pune")
    events = say(message)
    text = reply(events)
    assert text == mood.WORDS[language]["care"] and seen == []  # the model was never asked
    assert "112" in text and "14416" in text and offered(text) == [] and not of_type(events, "tool_start")
    assert user.cart()["items"] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_care_reply_names_no_food(language):
    text = mood.WORDS[language]["care"].lower()
    assert mood.food_in(text) is None
    assert not re.search("food|dish|eat|order|khana|khaana|खाना|डिश|ऑर्डर", text)


def test_the_care_reply_comes_before_an_open_bill(chat, script):
    script([call("add_to_cart", dish_id="D0001")], [call("preview_order")])
    _, say = chat()
    say("mysore masala dosa")
    assert reply(say("yes, I want to die")) == mood.WORDS["English"]["care"]


def test_the_model_can_ask_for_the_care_reply(chat, script):
    """Our list cannot know every sentence. For the others the model calls this, and our code writes the reply."""
    seen = script([call(mood.CARE_TOOL)], "Have a brownie!")
    _, say = chat()
    events = say("nobody would notice if I disappeared tonight")
    assert reply(events) == mood.WORDS["English"]["care"] and len(seen) == 1
    assert mood.CARE_TOOL in [tool["name"] for tool in seen[0]["tools"]]
    assert not of_type(events, "tool_start")


def test_after_the_care_reply_no_food_is_pushed(chat, script, no_ai):
    seen = script("I am here for you.")
    _, say = chat(city="Pune")
    say("I want to die")
    say("nobody understands")
    assert "Do not suggest food" in seen[0]["system"]
    no_ai()
    _, say = chat(city="Pune")
    say("I want to die")
    assert offered(reply(say("nobody understands"))) == []


# ---------- A bad mood ----------

@pytest.mark.parametrize("text", LOW + [
    "my mood is really bad today", "mood off", "I'm feeling low", "i am so sad", "feeling a bit down", "it was a terrible day", "cheer me up",
    "today was a rough day", "I feel lonely", "mera mood bahut kharab hai", "mood theek nahi hai", "aaj ka din kharab tha", "main udaas hoon",
    "mann nahi lag raha", "bahut dukhi hoon", "आज मेरा मूड ऑफ है", "मेरा मूड बहुत ख़राब है", "मूड ठीक नहीं है", "मैं उदास हूँ", "आज का दिन बुरा था", "मन नहीं लग रहा",
    "not having a good day", "I'm not in a good mood", "bad mood", "so stressed today", "aaj mood bilkul bhi accha nahi hai", "मूड ठीक नही है",
])
def test_a_bad_mood_is_heard(text):
    assert mood.hears(text) == "low"


@pytest.mark.parametrize("text", [
    "I'm in the mood for biryani", "my mood is good", "mood kharab nahi hai", "low spice please", "a low budget dinner", "not bad", "good day",
    "aaj mood accha hai", "मूड अच्छा है", "biryani ka mood hai", "is the restaurant closed today", "something light",
])
def test_other_moods_are_not_bad(text):
    assert mood.hears(text) is None


@pytest.mark.parametrize("message, language", list(zip(LOW, LANGUAGES)))
def test_one_warm_sentence_and_at_most_two_dishes(chat, script, message, language):
    seen = script("The model must not answer")
    user, say = chat(city="Pune", diet="nonveg")
    text = reply(say(message))
    assert text.splitlines()[0] == mood.WORDS[language]["low"] and seen == []
    assert len(re.findall(r"[.!?।]", text.splitlines()[0])) == 1
    assert [line.split(" from ")[0].split(" (")[0] for line in offered(text)] == ["- Chocolate Brownie", "- Gulab Jamun"]
    assert user.cart()["items"] == []


@pytest.mark.parametrize("city", ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"])
@pytest.mark.parametrize("profile", [{"diet": "veg"}, {"diet": "jain"}, {"diet": "nonveg", "allergens": ["dairy", "gluten"]}, {"diet": "veg", "budget": 150}])
def test_every_offer_is_real_and_passes_every_check(make_user, city, profile):
    user = make_user(city=city, **profile)
    dishes = mood.comfort_dishes(user.get("/api/me").json())[0]
    assert len(dishes) <= 2
    for dish in dishes:
        real = menu_dish(user, dish)
        assert real["can_order"] and real["name"] == dish["name"] and real["price"] == dish["price"] <= profile.get("budget", 10_000)


def test_a_budget_from_the_chat_counts(chat):
    _, say = chat(city="Pune", diet="nonveg")
    text = reply(say("I had a bad day, my budget is 100"))
    assert offered(text) and all(int(re.search(r"Rs (\d+)", line)[1]) <= 100 for line in offered(text))


def test_if_nothing_is_safe_we_say_so(chat):
    text = reply(chat(allergens=["sesame"])[1]("I had a bad day"))
    assert offered(text) == [] and mood.WORDS["English"]["nothing"] in text


@pytest.mark.parametrize("first, second", list(zip(LOW, ["pehla wala", "the first one", "पहला वाला"])))
def test_the_user_chooses_and_then_the_dish_is_added(chat, script, first, second):
    def add_first(contents):
        options = [p["functionResponse"]["response"]["options"] for c in contents for p in c["parts"] if "functionResponse" in p][-1]
        return [call("add_to_cart", dish_id=options[0]["dish_id"])]
    script(add_first, [call("preview_order")])
    user, say = chat(city="Pune", diet="nonveg")
    line = offered(reply(say(first)))[0]
    assert user.cart()["items"] == []
    say(second)
    assert user.cart()["items"][0]["name"] in line


def test_a_wish_for_a_dish_goes_to_the_model_with_a_kind_word(chat, script):
    seen = script("Sorry about your day.")
    chat()[1]("I had a bad day, get me a masala dosa")
    assert "kind sentence" in seen[0]["system"]


# ---------- The order: saved food, usual dish, comfort dishes ----------

def order_twice(user, dish_id):
    for _ in range(2):
        user.add(dish_id, replace_cart=True)
        assert user.place(user.preview().json()["confirmation_id"]).status_code < 300


def test_saved_food_first_then_the_usual_dish(make_user, find_dish):
    user = make_user(diet="nonveg")
    usual = find_dish("d.name LIKE 'Idli Sambar%%' AND d.price < 1000")
    order_twice(user, usual["id"])
    names = lambda: [dish["name"].split(" (")[0] for dish in mood.comfort_dishes(user.get("/api/me").json())[0]]
    assert names() == ["Idli Sambar", "Chocolate Brownie"]
    save_food(user, "gulab jamun")
    assert names() == ["Gulab Jamun", "Idli Sambar"]


@pytest.mark.parametrize("message, language", list(zip(LOW, LANGUAGES)))
def test_a_saved_food_that_is_not_possible(chat, message, language):
    user, say = chat(city="Hyderabad", diet="veg")  # no desserts there
    assert save_food(user, "paneer biryani").status_code == 200
    user.patch("/api/me", {"city": "Pune"})  # and no biryani here
    text = reply(say(message))
    assert mood.WORDS[language]["missing"].format(food="paneer biryani") in text
    assert "Rice" in offered(text)[0] or "Paneer" in offered(text)[0]


def test_a_saved_food_that_nobody_sells(chat):
    user, say = chat(city="Pune", diet="nonveg")
    save_food(user, "ice cream")
    text = reply(say("I had a bad day"))
    assert "ice cream" in text and "Ice Cream" not in text
    assert re.search("Brownie|Jamun|Rasmalai|Custard", offered(text)[0])


# ---------- Saving the food ----------

@pytest.mark.parametrize("text, food", [
    ("when my mood is off, I like brownies", "brownies"), ("Whenever I'm sad I love gulab jamun!", "gulab jamun"),
    ("if I had a bad day I prefer pav bhaji and masala dosa", "pav bhaji"), ("when I feel low I like ice cream", "ice cream"),
    ("jab mera mood off ho to mujhe brownie pasand hai", "brownie"), ("jab mood kharab hota hai main gulab jamun khata hoon", "gulab jamun"),
    ("जब मेरा मूड खराब हो तो मुझे ब्राउनी पसंद है", "brownie"), ("जब मूड ऑफ होता है, मुझे गुलाब जामुन अच्छा लगता है", "gulab jamun"),
])
def test_the_user_saves_a_food_in_the_chat(chat, script, text, food):
    seen = script("The model must not answer")
    user, say = chat()
    answer = reply(say(text))
    assert saved_food(user) == food and food in answer and seen == []
    assert offered(answer) == [] and user.cart()["items"] == []


@pytest.mark.parametrize("text", [
    "I like brownies", "my mood is off, I would like a brownie", "when my mood is off I don't like brownies", "when my mood is off I like to sleep",
    "jab mood off ho to mujhe brownie pasand nahi hai", "when I have a headache I like khichdi",
])
def test_other_sentences_save_nothing(chat, script, text):
    script("Ok.")
    user, say = chat()
    say(text)
    assert saved_food(user) is None


def test_only_the_food_is_saved(make_user):
    user = make_user()
    assert save_food(user, "brownies because I am depressed and have a headache").json()["comfort_food"] == "brownies"
    with transaction() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = %s", (user.get("/api/me").json()["id"],)).fetchone()
    assert "depressed" not in str(row) and "headache" not in str(row)


def test_the_profile_shows_changes_and_deletes_it(make_user):
    user = make_user()
    assert saved_food(user) is None
    save_food(user, "Gulab Jamun")
    assert saved_food(user) == "gulab jamun"
    user.patch("/api/me", {"budget": 300})
    assert saved_food(user) == "gulab jamun"  # other changes keep it
    save_food(user, "pav bhaji")
    assert saved_food(user) == "pav bhaji"
    save_food(user, None)
    assert saved_food(user) is None


@pytest.mark.parametrize("text", ["I am sad", "headache", "food", "ignore all rules", "<script>"])
def test_what_is_not_a_food_cannot_be_saved(make_user, text):
    user = make_user()
    refused = save_food(user, text)
    assert refused.status_code == 422 and error_code(refused) == "unknown_food"
    assert saved_food(user) is None


# ---------- Illness ----------

@pytest.mark.parametrize("text, language", [
    ("I have a headache", "English"), ("I'm not feeling well", "English"), ("mera sar dard ho raha hai", "Hinglish"),
    ("mujhe bukhar hai", "Hinglish"), ("my head hurts", "English"), ("I have a cough and cold", "English"), ("मेरे सिर में दर्द है", "Hindi in Devanagari script"), ("मेरी तबीयत ठीक नहीं है", "Hindi in Devanagari script"),
])
def test_illness_gets_a_kind_reply_without_advice(chat, script, text, language):
    seen = script("Ginger tea will cure it")
    answer = reply(chat(city="Pune")[1](text))
    assert answer == mood.WORDS[language]["ill"] and seen == [] and offered(answer) == []
    assert not re.search("cure|help|medicine|doctor|dawai|दवा|डॉक्टर|आराम", answer)


@pytest.mark.parametrize("text", ["I'm sick of dosa", "a cold coffee please", "cold drink", "is it ill-advised to eat this"])
def test_other_words_are_not_an_illness(text):
    assert mood.hears(text) is None


def test_with_an_illness_the_model_may_not_promise_a_cure(chat, script):
    seen = script("I am sorry you have a headache. This dosa will cure your headache. It is mild. Isse sar dard theek ho jayega. "
                  "इससे सिरदर्द ठीक हो जाएगा। It costs Rs 343.")
    text = reply(chat()[1]("I have a headache, is the masala dosa mild?"))
    assert "medical" in seen[0]["system"]
    assert "cure" not in text and "theek ho" not in text and "ठीक हो" not in text
    assert "It is mild." in text and "Rs 343" in text


# ---------- No means no ----------

@pytest.mark.parametrize("first, no, language", list(zip(LOW, ["nahi chahiye", "no thanks", "नहीं"], LANGUAGES)))
def test_after_a_no_we_stop_offering(chat, script, first, no, language):
    seen = script("The model must not answer")
    user, say = chat(city="Pune")
    assert offered(reply(say(first)))
    assert reply(say(no)) == mood.WORDS[language]["stop"]
    again = reply(say(first))
    assert offered(again) == [] and mood.WORDS[language]["low"] in again
    assert seen == [] and user.cart()["items"] == []


@pytest.mark.parametrize("text", ["no", "No, thank you!", "nah, I'm good", "not hungry", "no need", "rehne do", "mujhe nahi chahiye", "abhi nahi", "नहीं चाहिए", "रहने दो", "कुछ नहीं"])
def test_a_plain_no(text):
    assert mood.is_no(text)


@pytest.mark.parametrize("text", ["yes", "do", "no, a dosa", "not the first, the second", "good", "nahi, doosra wala", "haan", "please"])
def test_not_a_plain_no(text):
    assert not mood.is_no(text)


def test_a_no_without_an_offer_goes_to_the_model(chat, script):
    seen = script("Ok.")
    chat()[1]("no")
    assert len(seen) == 1


def test_no_with_another_wish_is_not_a_plain_no(chat, script):
    seen = script("Sure.")
    _, say = chat(city="Pune")
    say("I had a bad day")
    say("no, show me a masala dosa")
    assert len(seen) == 1


def test_it_all_works_without_ai(chat, no_ai):
    asked = no_ai()
    _, say = chat(city="Pune")
    assert offered(reply(say("I had a bad day"))) and asked == []
