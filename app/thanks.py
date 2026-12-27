""" "Okay, thank you." after an order: one short, friendly answer, at once and without the AI. It is never a yes."""
from app import chat_store
from app.chat_rules import THANKS, normal
from app.db import transaction
from app.hearing import GENIE, HELLO, only_hello, words_of

BYE = {"bye", "byebye", "goodbye", "बाय"}
OKAY = {"ok", "okay", "okey", "fine", "great", "perfect", "good", "nice", "cool", "theek", "thik", "accha", "acha", "ओके", "ठीक", "अच्छा", "बढ़िया"}
AROUND = set("you u so very much a lot for the that is that's all your help genie ji bhai yaar bahut bohot bas hai aapka ka aur and "
             "यू जी भाई यार बहुत बस है आपका का और thats".split())
ANSWERS = {
    "English": {"thanks": "Enjoy your meal!", "okay": "Great! Enjoy your meal.", "bye": "Bye! Enjoy your meal.", "hello": "Hi! What are you craving?",
                "fine": "I am great! What are you craving?"},
    "Hinglish": {"thanks": "Shukriya! Khaane ka mazaa lijiye.", "okay": "Badhiya! Khaane ka mazaa lijiye.", "bye": "Bye! Khaane ka mazaa lijiye.",
                 "hello": "Hi! Aaj kya khaane ka mann hai?", "fine": "Main badhiya hoon! Aaj kya khaane ka mann hai?"},
    "Hindi in Devanagari script": {"thanks": "शुक्रिया! खाने का मज़ा लीजिए।", "okay": "बढ़िया! खाने का मज़ा लीजिए।", "bye": "Bye! खाने का मज़ा लीजिए।",
                                   "hello": "Hi! आज क्या खाने का मन है?", "fine": "मैं बढ़िया हूँ! आज क्या खाने का मन है?"},
}


HOW_ARE_YOU = [set(words.split()) for words in ("how are you", "how are you doing", "kaise ho", "kaisi ho", "कैसी हो", "कैसे हो")]


def kind(message):
    """ "hello" (also only her name), "fine" for "how are you", "bye", "thanks", "okay", or None if one other word is in the message."""
    if only_hello(message):
        return "hello"
    if words_of(message) - {normal(word) for word in f"{GENIE}|{HELLO}".split("|") if word != "are"} in [{normal(word) for word in words} for words in HOW_ARE_YOU]:
        return "fine"
    said = set() if "?" in message else words_of(message)
    bye, thanks, okay = [{normal(word) for word in words} for words in (BYE, THANKS, OKAY)]
    if not said or not said <= bye | thanks | okay | {normal(word) for word in AROUND}:
        return None
    return "bye" if said & bye else "thanks" if said & thanks else "okay" if said & okay else None


def answer(user, message, language):
    """Our sentence, or None if there is no order in this chat, or if Genie has just asked something."""
    said = kind(message)
    if said in ("hello", "fine"):  # beside an open question, that question comes back instead (agent.py)
        asked = chat_store.bill_was_asked(user) or (chat_store.open_choice(user) or {}).get("just_asked")
        return None if asked else ANSWERS[language][said]
    if not said or "?" in (chat_store.last_reply(user) or "") or not ordered_lately(user):
        return None
    return ANSWERS[language][said]


def ordered_lately(user):
    with transaction() as conn:
        return conn.execute("SELECT 1 FROM orders WHERE user_id = %s AND placed_at > now() - interval '3 hours' LIMIT 1", (user["id"],)).fetchone()
