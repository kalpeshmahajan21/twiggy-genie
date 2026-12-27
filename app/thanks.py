""" "Okay, thank you, Genie", "good night" and small talk: one short, friendly answer, at once and without the AI. It is never a yes."""
import re

from app import chat_store
from app.chat_rules import THANKS, accepts_offer, normal
from app.db import transaction
from app.hearing import GENIE, HELLO, only_hello, words_of
from app.quantity import one_dish, only_dish

BYE = {"bye", "byebye", "goodbye", "बाय"}
OKAY = {"ok", "okay", "okey", "fine", "great", "perfect", "good", "nice", "cool", "theek", "thik", "accha", "acha", "ओके", "ठीक", "अच्छा", "बढ़िया"}
AROUND = set("you u so very much a lot for the that is that's all your help genie ji bhai yaar bahut bohot bas hai aapka ka aur and "
             "यू जी भाई यार बहुत बस है आपका का और thats".split())
ANSWERS = {
    "English": {"thanks": "Enjoy your meal!", "okay": "Great! Enjoy your meal.", "bye": "Bye! Enjoy your meal.", "hello": "Hi! What are you craving?",
                "fine": "I am great! What are you craving?", "order": "Sure! What would you like?",
                "anytime": "Anytime! Call me when you are hungry.", "nothing": "Nothing is ordered yet."},
    "Hinglish": {"thanks": "Shukriya! Khaane ka mazaa lijiye.", "okay": "Badhiya! Khaane ka mazaa lijiye.", "bye": "Bye! Khaane ka mazaa lijiye.",
                 "hello": "Hi! Aaj kya khaane ka mann hai?", "fine": "Main badhiya hoon! Aaj kya khaane ka mann hai?",
                 "order": "Zaroor! Aap kya lenge?", "anytime": "Kabhi bhi! Bhookh lage toh mujhe bulaiye.", "nothing": "Abhi kuch order nahi hua."},
    "Hindi in Devanagari script": {"thanks": "शुक्रिया! खाने का मज़ा लीजिए।", "okay": "बढ़िया! खाने का मज़ा लीजिए।", "bye": "Bye! खाने का मज़ा लीजिए।",
                                   "hello": "Hi! आज क्या खाने का मन है?", "fine": "मैं बढ़िया हूँ! आज क्या खाने का मन है?",
                                   "order": "ज़रूर! आप क्या लेंगे?", "anytime": "कभी भी! भूख लगे तो मुझे बुलाइए।", "nothing": "अभी कुछ order नहीं हुआ।"},
}


NAMES = {normal(word) for word in GENIE.split("|")}
AROUND_A_TALK = NAMES | {normal(word) for word in HELLO.split("|") if word != "are"}  # "are" is a way to write "arre"
SMALL_TALK = {
    "fine": re.compile(normal(r"how are you(?: doing)?(?: today)?|how(?: i)?s it going(?: today)?|what(?: i)?s up|kais[ei] ho|कैसी हो|कैसे हो")),
    "hello": re.compile(r"good ?(?:morning|afternoon|evening)"),
}
THAT_IS_ALL = re.compile(rf"(?<!\S)(?:{normal('(?:(?:no|nope|nahi|नहीं) )?(?:that(?: i)?s (?:all|it)|nothing (?:else|more)|(?:aur )?bas itna hi|बस इतना ही)')})(?!\S)")
GOOD_NIGHT = re.compile(rf"(?<!\S)(?:{normal('good ?night|shubh ratri|शुभ रात्रि')})(?!\S)")
CAN_YOU_ORDER = re.compile(r"\s*(?:can|could|will|would) you (?:please )?(?:order|get)(?: something| some food| food)?(?: for me)?(?: please)?(?=$|[\s,.?!])[\s,.?!]*", re.IGNORECASE)


def plain(message):
    """Small letters without signs: "What's up, Genie?" -> "whats up genie"."""
    return " ".join(re.sub(r"[.,!?;:।]", " ", re.sub("['’]", "", normal(message))).split())


def kind(message):
    """ "hello" (also only her name), "fine" for "how are you", "order" for "can you order for me?" without a dish,
    "bye", "thanks", "okay", or None if one other word is in the message."""
    if only_hello(message):
        return "hello"
    request = CAN_YOU_ORDER.match(message)
    if request and request.end() == len(message) and not accepts_offer(message):
        return "order"
    text = plain(message)
    talk = " ".join(word for word in text.split() if word not in AROUND_A_TALK)
    for name, pattern in SMALL_TALK.items():
        if pattern.fullmatch(talk):
            return name
    if "?" in message:
        return None
    said = words_of(GOOD_NIGHT.sub("bye", THAT_IS_ALL.sub("thanks", text)))
    bye, thanks, okay = [{normal(word) for word in words} for words in (BYE, THANKS, OKAY)]
    if not said or not said <= bye | thanks | okay | NAMES | {normal(word) for word in AROUND}:
        return None
    return "bye" if said & bye else "thanks" if said & thanks else "okay" if said & okay else None


def without_request(message):
    """ "Can you order for me a masala dosa?" -> "a masala dosa". Only if a dish follows, so "can you order it?" never becomes "order it"."""
    request = CAN_YOU_ORDER.match(message)
    if not request:
        return message
    dish = re.sub(r"(?:\s+for me)?[\s?]*$", "", message[request.end():], flags=re.IGNORECASE)
    return dish if one_dish(dish) or only_dish(dish) else message


def waits_for_an_answer(user):
    """Genie has just asked "Shall I place the order?" or "Which one?". Then agent.py answers, and the question stays open."""
    return chat_store.bill_was_asked(user) or (chat_store.open_choice(user) or {}).get("just_asked")


def answer(user, message, language):
    """Our sentence, or None if this is no such message, or if a bill or "Which one?" waits for an answer."""
    said = kind(message)
    if not said or waits_for_an_answer(user):
        return None
    if said in ("hello", "fine", "order"):
        return ANSWERS[language][said]
    if said == "okay" and ("?" in (chat_store.last_reply(user) or "") or not ordered_lately(user)):
        return None  # "okay" can also mean yes, so the model reads it
    return ANSWERS[language][said if ordered_lately(user) else "anytime"]


def ordered_lately(user):
    with transaction() as conn:
        return conn.execute("SELECT 1 FROM orders WHERE user_id = %s AND placed_at > now() - interval '3 hours' LIMIT 1", (user["id"],)).fetchone()
