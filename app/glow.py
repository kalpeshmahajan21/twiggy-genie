"""Which letters of an answer are about which dish. The page lets this card glow while Genie says them.

Our own answers know it already (choices.said). Here our server finds it in the words of the AI model: only dishes that a search really found."""
import re

from app.quantity import is_food

SENTENCE = re.compile(r"(?:[^.!?।\n]|\.(?=\d))+")  # the point in "3.2 km" ends nothing


def whole(words):
    """A pattern for a name or a price, but not inside a longer word or number."""
    return re.compile(rf"(?<![\w₹]){re.escape(words)}(?!\w)", re.IGNORECASE)


def named_dishes(sentence, dishes):
    """[(where the name begins, the dishes with this name)], in the order of the sentence. A name with a size comes before the name without it."""
    found, taken = [], set()
    names = {dish["name"] for dish in dishes} | {dish["name"].split(" (")[0] for dish in dishes}
    for name in sorted(names, key=len, reverse=True):
        for match in whole(name.rstrip(")")).finditer(sentence):
            start, end = match.span()
            before, after = sentence[:start].split(" ")[-2:-1], sentence[end:]
            other_dish = before and is_food(before[0].lower()) or re.match(r" \w+", after) and is_food(after.split()[0].lower())
            if taken & set(range(start, end)) or other_dish or after.startswith(" ("):  # "Egg Fried Rice" is not "Fried Rice"
                continue
            taken |= set(range(start, end))
            found.append((start, [dish for dish in dishes if name in (dish["name"], dish["name"].split(" (")[0])]))
    return sorted(found, key=lambda one: one[0])


def fits(dish, words):
    """How well these words describe the dish: its restaurant counts more than its price."""
    return 2 * bool(whole(dish["restaurant"]).search(words)) + bool(whole(f"₹{dish['price']}").search(words))


def best_of(dishes, *places):
    """The dish whose restaurant or price is said there. Else the first card."""
    for words in places:
        best = max(dishes, key=lambda dish: fits(dish, words))
        if fits(best, words):
            return best
    return dishes[0]


def marks(text, dishes):
    """[{"dish_id", "from", "to"}] for all sentences of the text. dishes: the cards on the page, in their order."""
    named = []
    for match in SENTENCE.finditer(text):
        sentence, start = match[0], match.start()
        found = named_dishes(sentence, dishes)
        if not found:  # "The cheapest is ₹120 from Chaat Hub 1": no name, but only one dish can be meant
            meant = [dish for dish in dishes if fits(dish, sentence)]
            top = max((fits(dish, sentence) for dish in meant), default=0)
            meant = [dish for dish in meant if fits(dish, sentence) == top]
            found = [(0, meant)] if len(meant) == 1 else []
        for i, (at, same_name) in enumerate(found):
            end = found[i + 1][0] if i + 1 < len(found) else len(sentence)
            dish = best_of(same_name, sentence[at:end], sentence)
            named.append({"dish_id": dish["dish_id"], "from": start + at, "to": start + end})
    return named
