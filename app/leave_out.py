"""What the user does not want in this one wish: "not gulab jamun", "without peanuts". And "non-veg", which leaves out everything else.

A dish is left out by its name, an allergen by our allergen data. This never changes the profile, and it can only hide more dishes, never fewer."""
from dataclasses import dataclass, field
from unicodedata import normalize

from app.catalog import name_words
from app.chat_rules import QUESTION_STARTS
from app.quantity import is_food, split_words, words
from app.safety import KNOWN_ALLERGENS, clean_allergens, dish_allergens

IN_HINDI = {"mungfali": "peanut", "moongfali": "peanut", "मूंगफली": "peanut", "मूँगफली": "peanut", "doodh": "milk", "dudh": "milk", "दूध": "milk", "डेयरी": "dairy",
            "anda": "egg", "ande": "egg", "machli": "fish", "ग्लूटेन": "gluten", "नट्स": "nut"}


def pattern(text):
    return words(normalize("NFC", text))  # the same way of writing ड़ as in split_words


NON_VEG = pattern(r"(?:non|नॉन|नान) (?:- )?(?:veg|vegetarian)|nonveg|nonvegetarian|नॉनवेज|मांसाहारी")
NOT = {"no", "not", "without", "avoid", "don't", "dont", "bina", "बिना", "nahi", "nahin", "नहीं", "नही", "mat", "मत"}
BEFORE = pattern(r"no|without|bina|बिना|(?<!why )not|except(?: for)?|other than|besides|apart from|anything but|(?:do not|don't|dont) (?:like|want|eat)")
AFTER = pattern(r"(?:(?:ke|के) )?(?:alawa|alava|siwa|siva|अलावा|सिवा|सिवाय)|(?:ke|के) (?:bina|बिना)|(?:ko|को) (?:chh?odkar|छोड़कर)"
                r"|(?:pasand|पसंद) (?:nahin?|नहीं|नही)|(?:nahin?|नहीं|नही) (?:pasand|पसंद|chahiye|चाहिए|khana|खाना|khani|खानी)")
DROPS = {"want", "chahiye", "चाहिए"}  # "I don't want the dosa" can be about the cart
JOINS = {"and", "or", "aur", "ya", "और", "या", "&"}
SMALL_WORDS = {"the", "any", "a", "an", "some", "more", "ka", "ki", "का", "की", "mujhe", "मुझे"}


@dataclass
class LeftOut:
    rest: str  # the message without these words
    foods: list = field(default_factory=list)  # the words of each dish
    allergens: set = field(default_factory=set)
    only_nonveg: bool = False
    drops: bool = False

    def __bool__(self):
        return bool(self.foods or self.allergens or self.only_nonveg)

    def names(self, name):
        return any(food <= name_words(name) for food in self.foods)

    def keeps(self, dish):
        contains = dish_allergens(dish)
        if self.allergens and (contains is None or self.allergens & set(contains)):  # not known is not good enough
            return False
        return not self.names(dish["name"]) and (not self.only_nonveg or dish["veg_type"] == "nonveg")

    def from_search(self, result):
        """The search result for the model, without these dishes."""
        places = [{**place, "matching_dishes": [dish for dish in place["matching_dishes"] if self.keeps(dish)]} for place in result["restaurants"]]
        return {**result, "restaurants": places, **{key: [dish for dish in result[key] if self.keeps(dish)] for key in ("best_deals", "close_dishes")}}


def allergens_of(word):
    """ "nuts" -> {"peanut", "tree_nut"}. Empty if this is no allergen that we know."""
    found = set(clean_allergens([IN_HINDI.get(word, word)]))
    return found if found <= KNOWN_ALLERGENS else set()


def first_things(said):
    """The dishes and allergens at the start of these words, and how many words that is: "gulab jamun and rasmalai please" -> 2 dishes, 4 words."""
    groups, used = [[]], 0
    for i, word in enumerate(said):
        listed = word == "," and all(map(allergens_of, groups[-1])) and allergens_of(said[i + 1] if i + 1 < len(said) else "")  # "milk, egg"
        if is_food(word) or allergens_of(word):
            groups[-1].append(word)
            used = i + 1
        elif groups[-1] and (word in JOINS or listed):
            groups.append([])
        elif groups[-1] or word not in SMALL_WORDS:
            break
    return [group for group in groups if group], used


def read(message):
    text = NON_VEG.sub("nonveg", " ".join(split_words(message)))
    said, gone = text.split(), set()
    out = LeftOut(text)
    for phrases, is_after in ((BEFORE, False), (AFTER, True)):
        for match in phrases.finditer(text):
            start, end = len(text[:match.start()].split()), len(text[:match.end()].split())
            groups, used = first_things(said[:start][::-1] if is_after else said[end:])
            for group in groups:
                if all(map(allergens_of, group)):
                    out.allergens |= set().union(*map(allergens_of, group))
                elif match[0] == "no" or group == ["veg"]:  # "no gulab jamun" is mostly "No, gulab jamun"
                    used = 0
                else:
                    out.foods.append({word.removesuffix("s") for word in group})
            if used:
                gone |= set(range(start - used, end) if is_after else range(start, end + used))
                out.drops = out.drops or bool(DROPS & set(match[0].split()))
    rest = [word for i, word in enumerate(said) if i not in gone]
    out.only_nonveg = "nonveg" in rest and not NOT & set(rest) and rest[0] not in QUESTION_STARTS
    out.rest = " ".join(word for word in rest if word != "nonveg" or not out.only_nonveg)
    return out
