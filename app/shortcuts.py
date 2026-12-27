"""Messages about dishes that are already on the screen: "यही order कर दो", "272 वाला", "make it three, and cheaper".

They need no AI. If one word is unknown, the answer is no, and then the model reads the message."""
import re

from app.catalog import name_words
from app.dish_list import CHEAPEST
from app.hindi_numbers import SMALL
from app.quantity import FILLER, NO, SORRY, is_food, read, split_words

THIS = set("this that yahi yehi yeh ye isko ise isi wahi यही ये यह इसे इसको इसी वही".split())
ORDER = set("order ऑर्डर आर्डर place प्लेस add want get take mangwa manga मंगवा मँगवा मंगा chahiye चाहिए lena लेना".split())
OTHER = set("जो i me my the a one it give kar karo kardo do de dena dijiye dijie कर करो करदो दो दे देना दीजिए दीजिये lo le लो ले wala wali wale वाला वाली वाले "
            "mujhe mere liye ke ko hi मुझे मेरे लिए के को ही rs rupees rupaye ₹ रुपये रुपए".split())
CHEAP = set("cheap cheaper cheapest sasta sasti saste sabse aur thoda and make price low lowest something show dikhao "
            "सस्ता सस्ती सस्ते सबसे और थोड़ा दिखाओ वाला वाली कर दो दे".split())
OF_THIS_PRICE = re.compile(r"(\d{2,5}) (?:₹ |rs |rupees |rupaye |रुपये |रुपए )?(?:wala|wali|wale|वाला|वाली|वाले)")
SIGNS = set(". , ! ; । ₹".split())


def only(words, *known):
    """True if every word is a food, a number or in these lists."""
    return all(is_food(word) or word.isdecimal() or word in SMALL or word in SIGNS | FILLER or any(word in some for some in known)
               for word in words)


EMPTY = {
    "English": "Your cart is empty right now. What would you like to order?",
    "Hinglish": "Aapka cart abhi khaali hai. Aap kya order karna chahenge?",
    "Hindi in Devanagari script": "आपका cart अभी खाली है। आप क्या order करना चाहेंगे?",
}


def only_a_number(text):
    """True for "make it two" without a dish. With an empty cart there is nothing to change, so our code asks for a dish."""
    items, words = read(text), split_words(text)
    return len(items) == 1 and items[0].change and not items[0].food and len(set(words) - SIGNS) > 1 and only(words, {"make"}, OTHER)


def on_screen(text, dishes):
    """The id of the dish that the user means, or None if we are not sure. dishes: the list on the screen, with one "pick"."""
    words = split_words(text)
    if "?" in words or not only(words, THIS, ORDER, OTHER):
        return None
    price = OF_THIS_PRICE.search(" ".join(words))
    if price:
        food = {word.removesuffix("s") for word in words if is_food(word)}
        matches = [dish for dish in dishes if dish["price"] == int(price[1]) and food <= name_words(dish["name"])]
        kinds = {frozenset(name_words(dish["name"])) for dish in matches}  # sizes are the same kind
        return matches[0]["dish_id"] if len(kinds) == 1 else None
    if THIS & set(words) and ORDER & set(words):
        return next((dish["dish_id"] for dish in dishes if dish.get("pick")), None)
    return None


SWAP = re.compile(r"(?<!\S)(?:(?:swap|change|replace)(?: it| the cart)?|badal (?:do|dijiye)|बदल (?:दो|दीजिए))(?!\S)")


def says_swap(text):
    """ "Swap it" and "yes, change it". It is only an answer to "Swap the cart?", see refused_swap in chat_store.py."""
    rest, found = SWAP.subn(" ", " ".join(split_words(text)))
    return bool(found) and all(word in SIGNS | FILLER | {"yes", "ok", "okay", "haan", "हाँ", "हां", "जी", "ji"} for word in rest.split())


def wants_cheaper(text):
    """ "cheaper" and "no, make it three, and cheaper": the same dish as before, for less money."""
    words = split_words(text)
    return bool(CHEAPEST.search(text.lower())) and "?" not in words and not any(is_food(word) for word in words) \
        and only(words, CHEAP, OTHER, NO, SORRY)
