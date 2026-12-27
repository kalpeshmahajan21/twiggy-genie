"""Several DIFFERENT dishes: a cuisine ("Chinese food"), or dishes named in one sentence ("Manchurian, noodles or rice?").

Our code lists the dishes, each with its lowest price. A dish that the user names then opens the normal "Which one?" of choices.py."""
import re

from app.catalog import INGREDIENTS, name_words
from app.choices import by, spoken
from app.dish_list import KINDS
from app.quantity import FILLER, NO, ORDER_WORDS, SIGNS, SORRY, is_food, split_words, words

CUISINES = {"Chinese": "chinese", "South Indian": "south indian", "North Indian": "north indian", "Street Food": "street foods?",
            "Desserts": "desserts?|sweets?|sweet dish(?:es)?|meetha|mitha|मीठा|मीठे", "Seafood": "sea ?food", "Healthy": "healthy"}
AROUND = set("food foods khana खाना khaana eat eating khane खाने khao something kuch कुछ dish dishes item items show list tell what which is are there do "
             "have any available today tonight dikhao दिखाओ dikha दिखा दिखाइए kaun कौन sa se si सा से सी hun hoon हूँ हूं mein like about how to milega मिलेगा with of in "
             "mera meri मेरा मेरी man mann मन raha rahi रहा रही ka का thoda थोड़ा थोडा feel craving hum हम".split())
ASKS = set("option options ऑप्शन ऑप्शंस jaise जैसे jaisa जैसा like or ya या show suggest dikhao दिखाओ what which any some have kuch कुछ ?".split())
AND = r" (?:,|and|or|&|plus|aur|और|ya|या) "
EGG = dict.fromkeys(["anda", "ande", "anday"], "egg")  # Hindi in English letters
NAMED = 4  # so many dishes are spoken by name. Of more, only the best rated and the cheapest. All of them are on the screen

TEXTS = {
    "English": {"few": "I found {count} {cuisine}dishes: {names}, from ₹{low}. Which one?", "and": " and ",
                "many": "I found {count} {cuisine}dishes. Best rated is {names}, from ₹{low}. Which one?", "cheapest": ". Cheapest is ",
                "missing": "Sorry, no {names} right now. "},
    "Hinglish": {"few": "{cuisine}{count} options hain: {names}, ₹{low} se. Kaun sa?", "and": " aur ",
                 "many": "{cuisine}{count} options hain. Sabse achhi rating: {names}, ₹{low} se. Kaun sa?", "cheapest": ". Sabse sasta: ",
                 "missing": "Sorry, abhi {names} nahi hai. "},
    "Hindi in Devanagari script": {"few": "{cuisine}{count} options हैं: {names}, ₹{low} से। कौन सा?", "and": " और ",
                                   "many": "{cuisine}{count} options हैं। सबसे अच्छी rating: {names}, ₹{low} से। कौन सा?", "cheapest": "। सबसे सस्ता: ",
                                   "missing": "Sorry, अभी {names} नहीं है। "},
}
IN_CUISINE = {"English": "{} ", "Hinglish": "{} mein ", "Hindi in Devanagari script": "{} में "}


# ---------- What the user wants ----------

def known(said):
    return all(word in ORDER_WORDS | NO | SORRY | SIGNS | FILLER | AROUND | ASKS for word in said)


def cuisine_of(message):
    """The cuisine, if the message asks for nothing else. "Light Chinese food" and "Chinese under 200" are for the model."""
    text = " ".join(split_words(message))
    for cuisine, pattern in CUISINES.items():
        rest, count = words(pattern).subn(" ", text)
        if count:
            says_no = NO & set(text[words(pattern).search(text).end():].split())  # "मुझे मीठा नहीं खाना"
            return cuisine if known(rest.split()) and not says_no else None
    return None


def ingredient_of(message):
    """ "egg" for "कुछ अंडे में मिलेगा?" and "something with egg". Else None: "an egg biryani" is a dish, and "egg under 200" is for the model."""
    said = [EGG.get(word, word) for word in split_words(message)]
    food = {word.removesuffix("s") for word in said if is_food(word)}
    asks = AROUND & set(said)
    return food.pop() if len(food) == 1 and food <= INGREDIENTS and asks and known([word for word in said if not is_food(word)]) else None


def dishes_of(message, always=False):
    """["veg manchurian", "paneer chilli"], if the message asks for options of several dishes, without any number. Else [].

    "Order a dosa and an idli" wants both, so the model reads it. always: there is no model, so we list the dishes."""
    said = split_words(message)
    parts = [[word.removesuffix("s") for word in part.split() if is_food(word)] for part in re.split(AND, f" {' '.join(said)} ")]
    parts = [" ".join(part) for part in parts if part]
    others = [word for word in said if not is_food(word) and not re.fullmatch(AND.strip(), word)]
    if len(parts) < 2 or any(word.isdecimal() for word in said) or any(words("|".join(CUISINES.values())).search(part) for part in parts):
        return []
    return parts if always or known(others) and ASKS & set(said) else []


# ---------- What Genie says and shows ----------

def base_name(name):
    return name.split(" (")[0]


def grouped(dishes):
    """The dishes by name, whatever the size and the restaurant. The best rated name is first. In a long list the cheapest one is next, because Genie names these two."""
    groups = {}
    for dish in sorted(dishes, key=lambda dish: KINDS["best"]({**dish, "id": dish["dish_id"]})):
        groups.setdefault(frozenset(name_words(dish["name"])), []).append(dish)
    groups = list(groups.values())
    if len(groups) > NAMED:
        cheapest = min(groups[1:], key=lowest_price)
        if lowest_price(cheapest) < lowest_price(groups[0]):
            groups.remove(cheapest)
            groups.insert(1, cheapest)
    return groups


def lowest_price(group):
    return by("cheapest", group)["price"]


def cards(groups):
    """One card for each dish: its best rated version, with the lowest price of all."""
    return [{**group[0], "name": base_name(group[0]["name"]), "price": lowest_price(group), "count": len(group),
             "places": len({dish["restaurant"] for dish in group})} for group in groups]


def question(groups, language, cuisine=None, missing=()):
    """How many dishes there are, their names, and "Which one?", as parts (see choices.said). Of a long list only the best rated and the cheapest one:
    a list of 12 seconds is too long to listen to."""
    texts, shown = TEXTS[language], cards(groups)
    is_long, low = len(shown) > NAMED, min(card["price"] for card in shown)
    before, after = [half.format(count=len(shown), cuisine=IN_CUISINE[language].format(cuisine) if cuisine else "", low=low)
                     for half in texts["many" if is_long else "few"].split("{names}")]
    parts = [(about_missing(missing, language) + before, None)]
    named = shown[:1 if shown[0]["price"] == low else 2] if is_long else shown  # the best rated one can also be the cheapest
    for i, card in enumerate(named):
        if i:
            parts.append((texts["cheapest"] if is_long else texts["and"] if i == len(named) - 1 else ", ", None))
        parts.append((card["name"], card["dish_id"]))
    return [*parts, (after, None)]


def about_missing(missing, language):
    return TEXTS[language]["missing"].format(names=", ".join(name.title() for name in missing)) if missing else ""


def choice(groups, text, named):
    """What open_choice remembers. Of each dish only the best, the cheapest and the fastest one, because "you choose" needs no others."""
    return {"dishes": [dish for group in groups for dish in spoken(group)], "spoken": [group[0]["dish_id"] for group in groups[:NAMED]],
            "query": "", "replace": False, "text": text, "named": named, "kinds": [base_name(group[0]["name"]) for group in groups]}
