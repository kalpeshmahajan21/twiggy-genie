"""How many the user wants. The model can forget it, so our code remembers it until the dish is in the cart.

read() finds the numbers of one message. Wish remembers them over several messages. Budgets, minutes, restaurant numbers and
ratings are removed first, so they are never read as a quantity. If a number is not clear, the answer is ASK."""
import re
from dataclasses import dataclass, field
from itertools import takewhile

from app.catalog import name_words
from app.chat_rules import BUDGET_AFTER, BUDGET_BEFORE, HINGLISH_WORDS, normal
from app.hindi_food import FOOD as ALL_NAMES, to_english
from app.hindi_numbers import SMALL, number_words_to_digits

ASK = "ask"
MOST = 99  # of one dish, the same limit as in the cart

PLACES = "cafe corner darbar express house hub junction kitchen point co"
NOT_FOOD = f"{PLACES} coastal combo desi dragon food green grill healthy indian large north regular royal south special spice street " \
           "sweet tadka tiffin urban"
FOOD = {word.removesuffix("s") for word in ALL_NAMES} - set(NOT_FOOD.split())
PLATES = set("dish dishes plate plates portion portions piece pieces serving servings item items x प्लेट पीस".split())
FILLER = set("please na yaar bhai ji jaldi abhi now again , . ? ! ; ।".split())
BEFORE_NUMBER = set("order want need get add me have just only exactly it them to total actually make take sirf bas no "
                    "सिर्फ बस".split())  # "I want 3", "make it 3", "sirf 3"


def words(pattern):
    """A pattern for whole words. \\b does not work here, because Python does not count Hindi vowel signs as letters."""
    return re.compile(rf"(?<!\S)(?:{pattern})(?!\S)")


# ---------- Numbers that are not a quantity ----------

N = r"\d+(?:\.\d+)?"
OTHER_NUMBERS = [
    words(r"half an? hour|half hour|aadhe ghante"),
    words(rf"{N} (?:mins?|minutes?|hours?|hrs?|ghante|ghanta|km|kms|baje|am|pm|stars?|ratings?|%|percent|days?|years?|din|g|gm|kg|ml|st|nd|rd|th|"
          r"मिनट|घंटे|घंटा|किमी|बजे|स्टार|दिन)"),
    words(rf"(?:rs|inr|₹)(?: \.)? {N}|{N} (?:rs|₹|rupees?|rupaye|rupay|bucks|रुपये|रुपए|रूपये|रुपया)"),
    re.compile(BUDGET_BEFORE), re.compile(BUDGET_AFTER),
    words(r"\d\d+ (?:ka|ki|wala|wali|wale|का|की|वाला|वाली|वाले)"),
    words(rf"(?:rated|rating|spice|level|रेटिंग)(?: (?:level|above|over|of|is|at|least))* {N}(?: or more| plus)?"),
    words(rf"(?:\S+ )?(?:{PLACES.replace(' ', '|')}) \d+"),  # Dosa House 41
    words(r"(?:option|number|no|flat|sector|floor|block|street|road|phase|pin|room|table|gate|lane|plot|tower) \d+"),
    words(r"(?:top|best|show|suggest|list|compare)(?: (?:me|the|top|best))* \d+"),  # "show me 3 dosas" orders nothing
    words(r"(?:in|at|by|before|after|till|until|within) \d+|not \d+|\d+ (?:nahi|nahin|नहीं)|\d{4,}"),
    words(r"\d+ (?:different|kinds?|types?|options?|choices?|alag)"),
]
PEOPLE = words(r"(?:(?:for|we are|(?:family|party|group) of|hum|हम) )?(\d+) (?:people|persons?|guests|friends|kids|adults|members|of us|log|"
               r"logo|logon|लोग|लोगों)(?: (?:hain|हैं|ke liye|के लिए))?|(?:family|party|group) of (\d+)|(\d+) (?:ke liye|के लिए)")
FOR_N = words(r"for (\d+)(?: (\S+))?")

TAKE_AWAY = words(r"remove|delete|minus|cancel|hata\S*|nikal\S*|हटा\S*|निकाल\S*|\d+ (?:less|fewer)|\d+ (?:\S+ )?(?:kam|कम) (?:kar|कर)\S*")
RANGE = words(r"\d+ (?:(?:or|to|-|–|ya|या|से) )?\d+")  # "2 or 3", and "do teen", which is 2 3
A_FEW = words(r"(?:few|several|multiple|kai|कई)")
QUESTION = words(r"(?:how|is|are|does|why|when|where|who) .*")
AND = words(r"and|plus|&|aur|और")

FORGET = words(r"forget (?:it|that)|never ?mind|start again|start over|rehne (?:do|de)|रहने (?:दो|दे)")
SWAP = words(r"instead|replace|swap|change|switch|rather|different|another|other|else|cheaper|badal\S*|jagah|dusra|dusri|doosra|doosri|"
             r"(?:kuch|koi) aur|sasta|बदल\S*|जगह|दूसरा|दूसरी|(?:कुछ|कोई) और|सस्ता")
CHANGE = words(r"make|change|only|sirf|सिर्फ")


# ---------- Reading one message ----------

@dataclass
class Item:
    quantity: int | str | None  # None: the user named this dish without a number
    food: set
    more: bool = False  # "2 more"
    soft: bool = False  # the 1 comes from "a dosa" or "ek dosa", which can be just a way of speaking
    change: bool = False  # "make it 3"


def is_food(word):
    return word.removesuffix("s") in FOOD


def split_words(text):
    """Small letters, Hindi food words in English letters, and a space around every sign and number: "x2," -> "x 2 ,"."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", normal(to_english(text)))
    text = re.sub(r"([,?!;।&₹–%()-]|(?<!\d)\.|\.(?!\d))", r" \1 ", text)
    return re.sub(r"(?<=\d)(?=[^\W\d])|(?<=\bx)(?=\d)", " ", text).split()


VERBS = set("kar de mangwa manga bhej bata dikha la daal dal laga rakh bana jod hata chhod badal कर दे मंगवा मँगवा मंगा भेज बता दिखा ला "
            "डाल लगा रख बना जोड़ हटा छोड़ बदल".split())
ASKED_TO_DO = set("you we they i can could would will please to what how".split())


def do_is_two(before, word, after):
    """ "do dosa" is two dosas, but "dosa do" means give me a dosa, and "kar do" and "do you" are not a number either."""
    said_before = [other for other in before if other not in SIGNS]
    if not after and (not before or (said_before and said_before[-1] in NO | SORRY)):
        return True  # "do", or a correction: "nahi, do"
    if not after or after[0] in FILLER or (before and before[-1] in VERBS):
        return False
    if before and is_food(before[-1]):
        return after[0] in PLATES | {"chahiye", "चाहिए", "kar", "कर"}
    if word == "दो":
        return True
    hinglish = bool(HINGLISH_WORDS & {*before, *after})
    known = is_food(after[0]) or after[0] in PLATES | set(SMALL) | {"aur", "ya", "more"}
    return not (before and before[-1] in ASKED_TO_DO) and (hinglish or known)


def one_is_a_number(before, after):
    """ "one dosa" and "make it one", but not "the cheaper one"."""
    if before and before[-1] in {"the", "this", "that", "which", "any"}:
        return False
    return (not before and (not after or after[0] not in FILLER)) or (bool(before) and before[-1] in BEFORE_NUMBER | {"not"}) \
        or any(is_food(word) or word in PLATES | {"more"} for word in after[:3])


def with_digits(tokens):
    """The message with every number word as digits. The 1 of "a dosa" and "ek dosa" is written as "~1"."""
    out = []
    for i, word in enumerate(tokens):
        before, after = tokens[:i], tokens[i + 1:]
        if word in ("do", "दो") and not do_is_two(before, word, after):
            word = "give"
        elif word == "one" and not one_is_a_number(before, after):
            word = "thing"
        elif word in ("a", "an", "ek", "एक") and any(is_food(near) for near in after[:3]) and after[0] not in ("few", "couple", "dozen"):
            word = "~1"
        out.append(word)
    text = " ".join(out)
    text = words(r"(?:a )?couple(?: of)?").sub("2", text)
    text = number_words_to_digits(text)
    text = words(r"half a dozen|half dozen").sub("6", text)
    text = words(r"(?:(\d+|a) )?(?:dozen|darjan|दर्जन)").sub(lambda m: str(12 * int(m[1] if m[1] and m[1] != "a" else 1)), text)
    # A word is left if it was not one clear number, such as "do teen" (2 or 3)
    return " ".join(str(SMALL[word]) if word in SMALL else word for word in text.split())


def one_number(before, number, after):
    """What a number means, from the words around it: a quantity, ASK, or None if it has nothing to do with the dishes."""
    near_food = any(is_food(word) or word in PLATES for word in after[:3])
    beside_food = near_food or any(is_food(word) for word in before)
    if number > MOST:
        return ASK if after and is_food(after[0]) else None
    if number == 0:
        return None
    if near_food or not before or before[-1] in BEFORE_NUMBER:
        return number
    if number <= 20 and (beside_food or after):
        return number
    return ASK if beside_food else None  # "dosa 90" can be a price


def read_part(part, change):
    """The items of a part without "and": each number starts a new item."""
    tokens = part.split()
    places = [i for i, word in enumerate(tokens) if word.isdecimal() or word == "~1"]
    items = []
    for start, end in zip(places, [*places[1:], len(tokens)]):
        after = tokens[start + 1:end]
        before = tokens[:start] if start == places[0] else []
        food = {word.removesuffix("s") for word in [*before, *after] if is_food(word)}
        soft = tokens[start] == "~1"
        quantity = 1 if soft else one_number(before, int(tokens[start]), after)
        if len(places) > 1 and start == places[0] and any(is_food(word) for word in before):
            quantity = ASK  # "dosa 2 idli 3": is it 2 dosas or 2 idlis?
        if quantity:
            more = bool(after) and after[0] in ("more", "extra")
            items.append(Item(quantity, food, more, soft, change or not food))
    return items


def join_parts(segment):
    """Split at commas, but keep a part without a number together with the part next to it."""
    parts = []
    for part in re.split(r" [,.?!;।] ", f" {segment} "):
        if parts and not (re.search(r"\d", part) and re.search(r"\d", parts[-1])):
            parts[-1] += f" {part}"
        else:
            parts.append(part)
    return parts


# ---------- Corrections: "one dosa, no sorry, two dosa" ----------

NO = set("no nahi nahin नहीं नही".split())
SIGNS = set(", . ; ! । -".split())
SORRY = set("sorry actually wait matlab सॉरी मतलब".split())
ALSO = words(r"add|also|too|bhi|भी|and|aur|और|plus|&")


def is_number(word):
    return word.isdecimal() or word == "~1"


def pieces_of(tokens):
    """Split a message where the person corrects themselves. One piece if there is no correction."""
    pieces = [[]]
    for i, word in enumerate(tokens):
        before, after = tokens[i - 1] if i else ",", tokens[i + 1] if i + 1 < len(tokens) else ""
        corrects = word in SORRY or (word == "mean" and before == "i") or (word == "make" and after == "it")
        if word in NO:
            told = before in SIGNS | NO | SORRY or is_number(before) or is_food(before)  # else "spicy nahi" or "flat no 12"
            goes_on = after in SIGNS | SORRY | NO or is_number(after) or (is_food(after) and word != "no")  # else "no onion"
            corrects = told and goes_on
            if corrects and is_number(before):
                pieces[-1].pop()  # "one, not one": the number that is taken back
        if word == "not" and is_number(after):
            corrects = True
        if corrects:
            pieces.append([])
        if not corrects or word == "make":
            took_back = before == "not" and is_number(word)
            pieces[-1] += [] if took_back else [word]
    return pieces


def corrected(old, new, piece):
    """The items after a correction. Each new item takes the place of the old one it is about, or of the last one."""
    if ALSO.search(piece) and not {word for item in old for word in item.food} & {word for item in new for word in item.food}:
        return old + new  # "one dosa, actually also two idli"
    left, result = list(old), list(old)
    for item in new:
        if not left:
            result.append(item)
            continue
        place = max(reversed(left), key=lambda other: len(other.food & item.food))
        left = [other for other in left if other is not place]
        quantity = place.quantity if item.quantity is None else item.quantity
        fixed = Item(quantity, item.food or place.food, item.more, change=item.change)
        result = [fixed if other is place else other for other in result]
    return result


def said_twice(items):
    """ "one dosa, two dosa": the same dish again, so the last number counts."""
    last = {frozenset(item.food): item for item in items}
    if any(item.more or not item.food or item.quantity in (None, ASK) for item in items):
        return items
    return [item for item in items if last[frozenset(item.food)] is item]


def read(text):
    """The dishes and quantities of one message, as a list of items. After a correction only the newest words count."""
    tokens = split_words(without_dropped(text)[0])
    if QUESTION.fullmatch(" ".join(tokens)):
        return []
    items = []
    for piece in pieces_of(with_digits(tokens).split()):
        piece = " ".join(piece)
        items = corrected(items, read_piece(piece), piece)
    return items


def read_piece(text):
    """The items of a message, or of a part of it, without a correction."""
    for pattern in OTHER_NUMBERS:
        text = " ".join(pattern.sub(" ", text).split())

    party = None  # "for two" is the quantity of every dish that has no number of its own

    def people(match):
        nonlocal party
        party = int(next(group for group in match.groups() if group))
        return " "

    def for_n(match):
        nonlocal party
        number, after = int(match[1]), match[2]
        if after and (is_food(after) or after in PLATES or after.isdecimal()):
            return match[0]  # "swap it for 2 dosas"
        if number <= 20:
            party = number
        return f" {after or ''} "

    text = " ".join(FOR_N.sub(for_n, PEOPLE.sub(people, text)).split())
    text = words(r"(?<!make it )~?(\d+) (?:aur|और)").sub(r"\1 more", text)  # but "make it 3 और cheaper" is 3
    change = bool(CHANGE.search(text))

    items = []
    for segment in AND.split(text):
        segment = segment.strip()
        food = {word.removesuffix("s") for word in segment.split() if is_food(word)}
        if TAKE_AWAY.search(segment):
            continue  # "remove 1 dosa": the model works out how many are left
        if RANGE.search(segment) or (food and A_FEW.search(segment)):
            items.append(Item(ASK, food))
            continue
        found = said_twice([item for part in join_parts(segment) for item in read_part(part, change)])
        items += found or ([Item(None, food)] if food else [])
    if party:
        items = items or [Item(None, set(), change=True)]
        for item in items:
            if item.quantity is None or item.soft:
                item.quantity, item.soft = min(party, MOST), False
    return items


# ---------- A message that needs no AI to be understood ----------

ORDER_WORDS = set("mere meri mujhe liye ke order karo kar do dena i want would like chahiye bhai please ek a an one "
                  "hey hi hello can could will you u me my for get give bring so okay ok the some i'd i'll "  # "Hey, can you order ... for me?"
                  "khane khana eat खाने खाना ka man mann मन raha rahi रहा रही kuch कुछ thoda थोड़ा sa सा hum हम instead "
                  "accha acha theek thik thanks thank अच्छा ठीक धन्यवाद शुक्रिया "
                  "kya aap tum sakte sakti ho hai क्या आप तुम सकते सकती हो हैं है हेलो ए "
                  "मेरे मेरी मुझे लिए के का में ऑर्डर करो कर दो देना चाहिए भाई प्लीज एक".split())


def in_order(food, text):
    """The words of a dish in the order of this text: "masala dosa"."""
    order = [word.removesuffix("s") for word in split_words(text)]
    return " ".join(sorted(food, key=lambda word: order.index(word) if word in order else len(order)))


def one_dish(text):
    """The food words, if the message names exactly one dish without a number. Other words are allowed. Else an empty set."""
    items = read(text)
    return items[0].food if len(items) == 1 and (items[0].quantity is None or items[0].soft) else set()


def only_dish(text):
    """The dish, if the message names one dish and nothing else, with or without a number. Else ""."""
    items = read(text)
    if len(items) != 1 or not items[0].food:
        return ""
    known = ORDER_WORDS | NO | SORRY | SIGNS | FILLER | set(SMALL)
    extra = [word for word in split_words(text) if not (is_food(word) or word in known or word.isdecimal() and int(word) <= MOST)]
    says_no = any(word in NO for word in split_words(text)[1:]) and re.search(rf"(?:{'|'.join(NO)}) (?:hai|है|chahiye|चाहिए|khana|खाना)", " ".join(split_words(text)))
    return "" if extra or says_no or QUESTION.fullmatch(" ".join(split_words(text))) else in_order(items[0].food, text)


def only_polite(text):
    """True for "so, can you do": nothing is left that our code does not understand, and no dish."""
    return set(split_words(text)) <= ORDER_WORDS | NO | SORRY | SIGNS | FILLER | {"it", "that", "something", "in", "mein", "में", "make"}


def has_number(text):
    """True for "2 dosa" and "one dosa", but not for "a dosa": then Genie names a dish and asks first."""
    return any(isinstance(item.quantity, int) and not item.soft for item in read(text))


# ---------- "Forget about the veg biryani, order a mutton biryani" ----------

DROP_BEFORE = words(r"(?:(?:forget|leave|skip|drop)(?: about)?|instead of)(?: (?:the|a|an|that|my))*")
DROP_AFTER = words(r"(?:(?:ko|को) )?(?:ch+od(?:o|ke|kar)?|छोड़(?:ो|के|कर|िए)?|छोड(?:ो|के|कर)?|(?:ki|की) (?:jagah|jagha|जगह)|(?:ke|के) (?:badle|बदले)|rehne do|रहने दो)(?: (?:do|दो|kar|कर|par|पर))?")


def without_dropped(text):
    """(the message without the dish that the user no longer wants, the words of that dish). Unchanged if no other dish is left."""
    said = " ".join(split_words(text))
    for pattern, is_after in ((DROP_BEFORE, False), (DROP_AFTER, True)):
        found = pattern.search(said)
        if not found:
            continue
        before, after = said[:found.start()].split(), said[found.end():].split()
        side = before[::-1] if is_after else after  # the dish is right next to these words
        dropped = list(takewhile(is_food, side))
        rest = [*before[:len(before) - len(dropped)], *after] if is_after else [*before, *after[len(dropped):]]
        if dropped and any(is_food(word) for word in rest):
            return " ".join(rest), {word.removesuffix("s") for word in dropped}
    return text, set()


# ---------- Remembering it ----------

@dataclass
class Wish:
    """What the user asked for and did not get yet."""
    items: list = field(default_factory=list)
    swap: bool = False  # the user wants something else than what is in the cart

    def hear(self, text):
        """The user said something. A message without a quantity changes nothing, so "you choose" keeps the 10."""
        plain = " ".join(split_words(text))
        if FORGET.search(plain):
            self.items, self.swap = [], False
            return
        self.swap = self.swap or bool(SWAP.search(plain))
        items = read(text)
        if not any(item.quantity for item in items):
            return
        only_soft = all(item.soft or item.quantity is None for item in items)
        if only_soft and any(item.quantity not in (None, 1) for item in self.items):
            self.items = [Item(ASK, set())]  # "10 biryanis", and then "a dosa": 10 or 1?
        else:
            self.items = items

    def find(self, name):
        """The item that this dish is for: the one with the most words of its name, or the only one that is left."""
        name = name_words(name)
        best = max(self.items, key=lambda item: (len(item.food & name), -len(item.food)), default=None)
        if best and (best.food & name or len({item.quantity for item in self.items}) == 1):
            return best
        return None

    def quantity_of(self, name, replaced=None):
        """The quantity for this dish, ASK, or None if the user did not say it. replaced: how many of the old dish were there."""
        item = self.find(name)
        if item:
            return ASK if item.soft and self.swap and (replaced or 1) > 1 else item.quantity
        if self.items:
            return ASK
        return replaced if self.swap else None

    def mode(self, name):
        """ "2 more" is added, "make it 3" is set. Otherwise the model knows it better."""
        item = self.find(name)
        return item and ("add" if item.more else "set" if item.change else None)

    def added(self, name):
        """This dish is in the cart now, so its quantity must not be used for another dish."""
        item = self.find(name)
        if item:
            self.items.remove(item)
        self.swap = False
