"""ONE dish, and several fit: how many there are, the question "which one?", and what the user answers.

It needs no AI. An answer only makes a bill, and the bill needs its own yes. If one word is unknown, the model reads the message."""
import re

from app.catalog import name_words
from app.dish_list import by, first_cards
from app.quantity import MOST, NO, SORRY, is_food, split_words, words
from app.shortcuts import ORDER, OTHER, THIS, only

YOU, CHOOSE = r"(?:you|tum|tumhi|aap|aaphi|तुम|आप)(?: (?:hi|khud|ही|खुद))?", r"(?:choose|pick|decide|select|chuno|chun|चुनो|चुन|चुनिए|डिसाइड|सिलेक्ट)"
PATTERNS = {
    "fastest": words(r"(?:the )?(?:fastest|quickest)|(?:sabse )?(?:jaldi|tez) wal[aei]|sabse (?:jaldi|tez)|(?:सबसे )?(?:जल्दी|तेज|तेज़) वाल[ाेी]|सबसे (?:जल्दी|तेज|तेज़)"),
    "cheapest": words(r"(?:the )?cheapest|(?:the )?lowest price|sabse sast[aei]|sast[aei] wal[aei]|सबसे सस्त[ाेी]|सस्त[ाेी] वाल[ाेी]"),
    "best": words(rf"(?:जिसकी|jiski) (?:rating|रेटिंग) (?:(?:भी|bhi) )?(?:अच्छी|ach+hi)(?: (?:हो|ho|है|hai))?|(?:the )?(?:best|top|highest)(?: (?:rated|rating))?|sabse (?:ach+h?[aei]|badhiya)|सबसे (?:अच्छ[ाेी]|बढ़िया)|{YOU} {CHOOSE}(?: (?:it|for me))?"
                  r"|your choice|up to you|any(?: one| of them)?|whatever|surprise me|koi bhi|कोई भी|कोई सा भी"),
}
PLACES_IN_LIST = {"first": 0, "1st": 0, "pehla": 0, "pehli": 0, "पहला": 0, "पहली": 0, "पहले": 0,
                  "second": 1, "2nd": 1, "dusra": 1, "dusri": 1, "doosra": 1, "doosri": 1, "दूसरा": 1, "दूसरी": 1, "दूसरे": 1,
                  "third": 2, "3rd": 2, "teesra": 2, "teesri": 2, "तीसरा": 2, "तीसरी": 2, "तीसरे": 2}
SIZE = words(r"(large|regular|combo|special)(?: (?:size|one|wal[aei]|वाल[ाेी]))?")
MORE_WORDS = set("yes haan हाँ हां from se से at with of rated rating rate star stars रेटिंग स्टार number option नंबर ऑप्शन can you could take select choose "
                 "tell batao bataiye बताओ बताइए suggest recommend show dikhao दिखाओ is है hai na ना जो वो भी हो".split())
TELL = set("tell batao bataiye बताओ बताइए suggest recommend show dikhao दिखाओ".split())
ASKING = set("order get want add give bring can could no actually chahiye चाहिए mangwa mangwao ऑर्डर".split())

TEXTS = {
    "English": {
        "found": "I found {count}", "in_places": " dishes from {places} restaurants", "in_place": " dishes from {place}",
        "end": ".",
        "best": "best rated", "cheapest": "cheapest", "fastest": "fastest", "and": " and ", "option": " {labels} is {facts}.",
        "facts": "{name}₹{price} from {restaurant}, {km}{eta} minutes", "km": "{km} km, ", "short": "{name}₹{price} from {restaurant}", "which": " Which one?", "offer": ". Would you like this one?",
        "make_bill": " Shall I make the bill?", "nothing": "Sorry, I found nothing that fits. Would you like to try something else?",
        "same_price": "{count} of them cost ₹{price}:", "stars": " {rating} stars from {restaurant},"},
    "Hinglish": {
        "found": "Mujhe {count} mile", "in_places": " dishes {places} restaurants se", "in_place": " dishes {place} se",
        "end": ".",
        "best": "sabse achhi rating", "cheapest": "sabse sasta", "fastest": "sabse jaldi", "and": " aur ", "option": " {labels}: {facts}.",
        "facts": "{name}₹{price}, {restaurant} se, {km}{eta} minute", "km": "{km} km, ", "short": "{name}₹{price}, {restaurant} se", "which": " Kaun sa chahiye?", "offer": ". Yeh chahiye?",
        "make_bill": " Bill bana doon?", "nothing": "Sorry, kuch sahi nahi mila. Kuch aur dekhein?",
        "same_price": "{count} ka price ₹{price} hai:", "stars": " {rating} star {restaurant} se,"},
    "Hindi in Devanagari script": {
        "found": "मुझे {count} मिले", "in_places": " dishes {places} restaurants से", "in_place": " dishes {place} से",
        "end": "।",
        "best": "सबसे अच्छी rating", "cheapest": "सबसे सस्ता", "fastest": "सबसे जल्दी", "and": " और ", "option": " {labels}: {facts}।",
        "facts": "{name}₹{price}, {restaurant} से, {km}{eta} मिनट", "km": "{km} km, ", "short": "{name}₹{price}, {restaurant} से", "which": " कौन सा चाहिए?", "offer": "। यह चाहिए?",
        "make_bill": " Bill बना दूँ?", "nothing": "Sorry, कुछ सही नहीं मिला। कुछ और देखें?",
        "same_price": "{count} का price ₹{price} है:", "stars": " {rating} star {restaurant} से,"},
}


# ---------- The question ----------

SPOKEN = ("best", "cheapest")  # a long list is hard to listen to, so the fastest one is only on its card


def spoken(dishes):
    """The dishes that Genie names, in the order of the cards: the best rated and the cheapest one, or one dish if it is both."""
    named = [by(kind, dishes) for kind in SPOKEN]
    return [dish for dish in first_cards(dishes) if any(dish is one for one in named)]


def facts(dish, language, with_km, with_name):
    """ "₹272 from Tiffin Cafe 71, 3.2 km, 29 minutes"."""
    text = TEXTS[language]
    km = text["km"].format(km=dish["km"]) if with_km else ""
    return text["facts"].format(**{**dish, "name": f"{dish['name']}, " if with_name else "", "km": km, "eta": dish["eta_minutes"]})


def said(parts):
    """An answer is built as parts: [(words, the dish_id that they are about, or None)].
    Returns the text, and which letters are about which dish. The page lets this card glow while Genie says them."""
    text, named = "", []
    for words_, dish_id in parts:
        if dish_id:
            named.append({"dish_id": dish_id, "from": len(text), "to": len(text) + len(words_)})
        text += words_
    return text, named


def question(dishes, language, budget=False):
    """How many fit, the best rated one, the cheapest one, and "Which one?", as parts. budget: the user gave one, so we also say from how many restaurants.

    Everything else is on the cards: a list of 20 seconds is too long to listen to."""
    text = TEXTS[language]
    places = {dish["restaurant"] for dish in dishes}
    names = {frozenset(name_words(dish["name"])) for dish in dishes}
    where = text["in_places" if len(places) > 1 else "in_place"].format(places=len(places), place=min(places)) if budget else ""
    parts = [(text["found"].format(count=len(dishes)) + where + text["end"], None)]
    for dish in spoken(dishes):
        labels = text["and"].join(text[kind] for kind in SPOKEN if by(kind, dishes) is dish)
        about = text["short"].format(**{**dish, "name": f"{dish['name']}, " if len(names) > 1 else ""})
        parts.append((text["option"].format(labels=labels[0].upper() + labels[1:], facts=about), dish["dish_id"]))
    return [*parts, (text["which"], None)]


def offer(dishes, language):
    """Our own words for what a search found, if the model's words cannot be used."""
    return facts(dishes[0], language, False, True) + TEXTS[language]["offer"] if dishes else TEXTS[language]["nothing"]


def same_price_question(dishes, language):
    """Two or more have the price that the user said, so the rating and the restaurant tell them apart."""
    text = TEXTS[language]
    options = [(text["stars"].format(**dish), dish["dish_id"]) for dish in dishes[:3]]
    options[-1] = (options[-1][0].rstrip(",") + ".", options[-1][1])
    return [(text["same_price"].format(count=len(dishes), price=dishes[0]["price"]), None), *options, (text["which"], None)]


# ---------- What the user wants ----------

def wish(message):
    """("best", "cheapest", "fastest" or None, the message without these words)."""
    text = " ".join(split_words(message))
    for kind, pattern in PATTERNS.items():
        if pattern.search(text):
            return kind, pattern.sub(" ", text)
    return None, message


def best_on_screen(message, dishes):
    """The dish of the list that "the best one" and "सबसे सस्ता वाला order कर दो" mean, or None."""
    kind, rest = wish(message)
    said = split_words(rest)
    if not kind or not dishes or any(is_food(word) for word in said) or not (TELL | ORDER) & set(said) or not only(said, THIS, ORDER, OTHER, MORE_WORDS):
        return None
    return by(kind, dishes)


def only_tells(message):
    """ "Tell me the best one" gets a question. "Order the best one" gets the bill."""
    said = set(split_words(message))
    return bool(TELL & said) and not ORDER & said


def one_question(dish, language, kind):
    """The best one of the list, and "Shall I make the bill?", as parts."""
    text = TEXTS[language]
    label = text[kind][0].upper() + text[kind][1:]
    return [(text["option"].format(labels=label, facts=text["short"].format(**{**dish, "name": f"{dish['name']}, "})).strip(), dish["dish_id"]), (text["make_bill"], None)]


def size_of(message):
    """("Large", the message without it) for "Chilli Paneer करो, large वाला". No size: ("", the message)."""
    text = " ".join(split_words(message))
    size = SIZE.search(text)
    return (size[1].title(), SIZE.sub(" ", text)) if size else ("", message)


def corrects(message):
    """ "No, actually ...": the new dish takes the place of the one in the cart."""
    return bool((NO | SORRY | {"instead"}) & set(split_words(message)))


def asks_to_order(message):
    """ "Can you order a masala dosa?" beside a bill is an order, but "masala dosa spicy?" is a question."""
    return bool(ASKING & set(split_words(message)))


def answer(message, choice):
    """The dishes that the user can mean. One: that is it. Several: ask again. None of them: we did not understand it."""
    dishes, named = choice["dishes"], [dish for dish in choice["dishes"] if dish["dish_id"] in choice["spoken"]]
    text = re.sub(r"(\d) point (\d)", r"\1.\2", " ".join(split_words(message)))
    kind, rest = wish(text)
    said = rest.split()
    numbers = {word for word in said if re.fullmatch(r"\d+(\.\d+)?", word)}
    place_words = {dish["dish_id"]: set(split_words(f"{dish['restaurant']} {dish['name']}")) - {"(", ")"} for dish in dishes}
    asked = {word for word in said if any(word in of_dish for of_dish in place_words.values()) and not is_food(word) and word not in OTHER}
    if not only([word for word in said if word not in asked | numbers], THIS, ORDER, OTHER, MORE_WORDS, PLACES_IN_LIST, NO, SORRY):
        return []

    place = next((PLACES_IN_LIST[word] for word in said if word in PLACES_IN_LIST), None)
    if place is not None:
        said_first = {one["dish_id"]: one["from"] for one in choice.get("named") or []}
        cards = sorted(first_cards(dishes), key=lambda dish: said_first.get(dish["dish_id"], float("inf")))
        return cards[place:place + 1]
    prices = numbers & {str(dish["price"]) for dish in dishes}
    ratings = numbers & {str(dish["rating"]) for dish in dishes}
    unknown = [number for number in numbers - prices - ratings - asked if "." in number or int(number) > MOST]
    food = {word.removesuffix("s") for word in said if is_food(word)}
    found = [dish for dish in dishes if (not prices or str(dish["price"]) in prices) and (not ratings or str(dish["rating"]) in ratings)
             and asked <= place_words[dish["dish_id"]] and food <= name_words(dish["name"])]
    if unknown or not (kind or prices or ratings or asked or food and len(found) < len(dishes)):
        return []
    if kind:
        return [by(kind, found)] if found else []
    heard = [dish for dish in found if dish in named]
    if not prices and len(heard) == 1:
        return heard  # "Tiffin Cafe wala": the one that Genie just named
    return list({(dish["rating"], dish["restaurant"], dish["price"]): dish for dish in reversed(found)}.values())[::-1]
