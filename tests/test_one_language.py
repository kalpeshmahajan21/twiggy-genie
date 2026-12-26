"""An answer is in one language, and a script that we do not support is never searched or ordered."""
import pytest

from app.chat_rules import in_one_language, is_other_script
from tests.test_chat import call, chat, of_type, quantities, reply, script, tool_ends  # noqa: F401

HINDI, HINGLISH = "Hindi in Devanagari script", "Hinglish"
MIXED = "Mysore Masala Dosa (Combo) from Tiffin Cafe 71 ₹272 में है।"  # this was said to a user who wrote English


@pytest.mark.parametrize("text, language, left", [
    (MIXED, "English", ""), ("I found one. " + MIXED, "English", "I found one. "),
    ("Masala Dosa is ₹272.", "English", "Masala Dosa is ₹272."),
    ("Aapko masala dosa chahiye? It is ₹272.", "English", "It is ₹272."),
    ("Masala Dosa, ₹272 में है।", HINDI, "Masala Dosa, ₹272 में है।"), ("Masala Dosa (Special), ₹286.", HINDI, "Masala Dosa (Special), ₹286."),
    ("I found it for you. यह ₹272 का है।", HINDI, "यह ₹272 का है।"),
    ("Yeh ₹272 ka hai.", HINGLISH, "Yeh ₹272 ka hai."), ("यह ₹272 का है।", HINGLISH, ""), ("I have found it for you.", HINGLISH, "")])
def test_sentences_of_another_language_are_taken_out(text, language, left):
    assert in_one_language(text, language) == left


def test_the_answer_of_the_model_is_replaced_by_our_own_sentence(chat, script):
    script([call("search_restaurants", query="mysore masala dosa")], MIXED)
    text = reply(chat(city="Pune")[1]("which mysore masala dosa is good?"))
    assert "है" not in text and "₹272 from Tiffin Cafe 71" in text and text.endswith("?")


def test_without_a_search_we_ask_the_user_to_say_it_again(chat, script):
    script("आपको क्या चाहिए?")
    user, say = chat()
    assert reply(say("something nice")) == "Sorry, please say that again."
    assert user.get("/api/chat").json()["messages"][-1]["text"] == "Sorry, please say that again."


@pytest.mark.parametrize("text", ["எனக்கு 2 மசாலா தோசை வேண்டும்", "నాకు మసాలా దోశ కావాలి", "ನನಗೆ ಮಸಾಲ ದೋಸೆ ಬೇಕು", "2 masala dosa வேண்டும்", "আমার বিরিয়ানি চাই"])
def test_another_script_is_not_searched_and_not_ordered(chat, script, text):
    asked = script()
    user, say = chat(city="Pune")
    events = say(text)
    assert asked == [] and tool_ends(events) == [] and quantities(user) == {}
    assert "English, Hindi and Hinglish" in reply(events) and "समझती" in reply(events)


def test_a_number_in_another_script_is_forgotten(chat, script):
    script()
    user, say = chat(city="Pune")
    say("எனக்கு 5 மசாலா தோசை வேண்டும்")
    say("best mysore masala dosa")
    assert quantities(user) == {"Mysore Masala Dosa": 1}


def test_another_script_after_a_bill_orders_nothing(chat, script):
    script()
    user, say = chat(city="Pune")
    say("2 masala dosa")
    say("ஆம்")
    assert user.get("/api/orders/latest").status_code == 404


@pytest.mark.parametrize("text", ["2 masala dosa", "मुझे दो डोसा चाहिए", "Café ₹200!", "👍", "", "2"])
def test_our_own_scripts(text):
    assert not is_other_script(text)


@pytest.mark.parametrize("message, said, answer", [
    ("something from the moon under 150", "मुझे कुछ नहीं मिला।", "Sorry, I found nothing that fits. Would you like to try something else?"),
    ("mujhe chand ka khana chahiye", "मुझे कुछ नहीं मिला।", "Sorry, kuch sahi nahi mila. Kuch aur dekhein?"),
    ("मुझे चाँद का खाना चाहिए", "I have found nothing for you.", "Sorry, कुछ सही नहीं मिला। कुछ और देखें?")])
def test_a_search_that_found_nothing_is_not_say_it_again(chat, script, message, said, answer):
    """In the evals Genie said "please say that again" to a clear message, because Sarvam answered in the wrong language."""
    script([call("search_restaurants", query="moon cheese")], said)
    user, say = chat()
    assert reply(say(message)) == answer
    assert quantities(user) == {}
    say("yes")  # it is no question about a bill
    assert user.get("/api/orders/latest").status_code == 404
