"""While a bill waits, the AI model may change the cart only if the user's newest message asks for a change.

In a real recording "Order pe kar do" was written as "Order pay kar do", and the model swapped the dish, which nobody had asked for."""
import re

from app.chat_rules import normal
from app.quantity import is_food, read, split_words

CHANGE = {normal(word) for word in (
    # put in, take out, swap
    "add remove swap change replace switch instead delete drop skip clear undo without extra also too only less more another other others "
    "different else double both back previous old "
    "hatao hata hatado nikalo nikal badlo badal badle jodo jod dalo daal aur doosra doosri dusra dusri dusre bina sirf bhi kam zyada jyada kuch pehle pehla "
    "और हटाओ हटा निकालो निकाल बदलो बदल जोड़ो जोड़ डालो डाल दूसरा दूसरी दूसरे बिना सिर्फ भी कम ज़्यादा ज्यादा कुछ पहले पहला पहली ऐड एड चेंज रिमूव "
    # price, time, place
    "cheap cheaper cheapest price under below within budget rs rupees fast faster fastest quick quicker quickest sooner minute minutes min "
    "from restaurant near nearer nearest closer "
    "sasta sasti saste mehnga jaldi rupaye andar minat सस्ता सस्ती सस्ते जल्दी रुपये रुपए अंदर मिनट रेस्टोरेंट "
    # which one, which size, which kind
    "small smaller big bigger large larger medium full half regular size special combo first second third last best better top rated "
    "bada badi bade chhota chhoti chota choti accha achha बड़ा बड़ी बड़े छोटा छोटी अच्छा "
    "light lighter healthy healthier spicy spicier mild sweet something veg vegetarian vegan jain nonveg egg halka teekha meetha हल्का तीखा मीठा वेज"
).split()}


def wants_change(message, restaurants):
    """True if the message names a dish, a restaurant, a number, or has a word of change. restaurants: the names in the user's city."""
    words = set(split_words(message))
    if words & CHANGE or any(is_food(word) or word.isdecimal() for word in words):
        return True
    if any(item.quantity is not None for item in read(message)):
        return True
    text = f" {' '.join(split_words(message))} "
    return any(f" {' '.join(split_words(re.sub(r'[0-9]+', '', name)))} " in text for name in restaurants)
