"""A clear no to "Shall I place the order?". It needs no AI, and it can only stop an order, never place one."""
import re

from app.hindi_food import to_english
from app.mood import NO, NO_AND_POLITE, plain, words_of

THE_ORDER = r"(?: (?:it|this|that|everything|all|(?:the|my|this) (?:order|bill|cart)|order))?"
CANCEL = re.compile("|".join(rf"(?<!\S)(?:{plain(pattern)})(?!\S)" for pattern in (
    rf"not at all|cancel{THE_ORDER}|leave it|forget (?:about )?(?:it|that)|never ?mind",
    r"(?:i )?(?:do not|dont|don t) (?:want|need)(?: (?:it|this|that|anything|to order))?(?: (?:anymore|any more|now))?",
    r"rehne (?:do|de)|jaane (?:do|de)|bilkul nahin?|(?:order )?cancel kar(?: do| de|o)|(?:mujhe )?(?:yeh |ye )?nahin? chahiye",
    r"रहने (?:दो|दे|दीजिए)|जाने (?:दो|दे)|बिल्कुल नहीं|(?:order )?(?:कैंसिल|कैंसल|cancel|रद्द)(?: कर)?(?: दो| दे| दीजिए|ो)?|(?:मुझे )?(?:यह |ये )?नहीं चाहिए",
)))
POLITE = {plain(word) for word in NO_AND_POLITE | {"sorry", "actually", "just", "genie"}}

WORDS = {
    "English": {"change": "Okay, I did not order it. What would you like to change?", "empty": "Okay, your cart is empty now. Nothing was ordered."},
    "Hinglish": {"change": "Theek hai, order nahi kiya. Kya badalna hai?", "empty": "Theek hai, aapka cart ab khali hai. Kuch order nahi hua."},
    "Hindi in Devanagari script": {"change": "ठीक है, order नहीं किया। क्या बदलना है?", "empty": "ठीक है, आपका cart अब खाली है। कुछ order नहीं हुआ।"},
}


def kind(message):
    """ "no", "cancel" (a strong no) or None. "No, make it two" is a change, so it is None."""
    text, cancels = CANCEL.subn(" ", words_of(to_english(message)))
    words = set(text.split())
    if "?" in message or not words <= POLITE:
        return None
    return "cancel" if cancels else "no" if words & {plain(word) for word in NO} else None


def asked_what_to_change(text):
    return text in [words["change"] for words in WORDS.values()]
