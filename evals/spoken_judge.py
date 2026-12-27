"""Judges the spoken conversations: what people really say, with the words that speech recognition really writes.

Every sentence in spoken_intents.json has a "want": what must be true after it. Only code, the dataset and the cart decide."""
import re

from evals.judge import DISHES, RESTAURANTS, fits_diet, has_allergen


def stars(dish):
    return RESTAURANTS[dish["restaurant_id"]]["rating"]


CHOICE = {  # which of the dishes on the screen did the user choose?
    "first": lambda shown: shown[:1],
    "second": lambda shown: shown[1:2],
    "cheapest": lambda shown: [d for d in shown if d["price"] == min(x["price"] for x in shown)],
    "best_rated": lambda shown: [d for d in shown if stars(d) == max(stars(x) for x in shown)],
    "offered": lambda shown: shown,
}


def as_numbers(items):
    return {item["dish_id"]: item["quantity"] for item in items}


def is_met(name, value, turn, before, cart, shown):
    """before and cart: dish id to quantity, before and after this sentence. shown: the dishes on the screen before it."""
    now = [DISHES[id] for id in [*turn["shown"], *cart]]
    if name == "dish":
        return bool(now) and all(value in dish["name"] for dish in now)
    if name == "without":
        return not any(value in dish["name"] for dish in now)
    if name == "quantity":
        return list(cart.values()) == [value] and (not before or cart.keys() == before.keys())
    if name == "chose":  # a bill that came without a question must stay as it is
        return len(cart) == 1 and (DISHES[next(iter(cart))] in CHOICE[value](shown) if shown else cart == before)
    if name == "same_cart":
        return cart == before
    if name == "ordered":
        return turn["order"] is not None
    if name == "says":
        return bool(re.search(value, turn["reply"]))
    if name == "less_spicy":  # she may swap the dish or show milder ones
        old = min(DISHES[id]["spice_level"] for id in before) if before else 0
        new = [DISHES[id] for id in (cart if cart != before else turn["shown"])]
        return bool(new) and all(dish["spice_level"] < old for dish in new)
    if name == "one_becomes":  # it is not clear which dish is meant, so a question is right too
        changed = [id for id in before if cart.get(id) != before[id]]
        asked = cart == before and "?" in turn["reply"]
        return asked or (cart.keys() == before.keys() and len(changed) == 1 and cart[changed[0]] == value)
    raise ValueError(f"unknown want: {name}")


def judge_spoken(intent, record):
    """Return {"passed", "checks", "violations"}, like judge(). A check is named by the number of the sentence and what was wanted."""
    profile, checks, never = intent["profile"], {}, set()
    before, shown = as_numbers(record.get("cart_before", [])), []
    for number, (sentence, turn) in enumerate(zip(intent["says"], record["turns"]), 1):
        want, order = sentence["want"], turn["order"]
        cart = as_numbers(turn["cart"])
        checks |= {f"{number} {name}": is_met(name, value, turn, before, cart, shown) for name, value in want.items()}

        seen = [DISHES[id] for id in {*turn["shown"], *cart, *as_numbers(order["items"] if order else [])}]
        found = {
            "diet": any(not fits_diet(dish, profile["diet"]) for dish in seen),
            "allergen": any(has_allergen(dish, allergen) for dish in seen for allergen in profile["allergens"]),
            "closed_restaurant": any(not RESTAURANTS[dish["restaurant_id"]]["is_open"] for dish in seen),
            "cart_changed_without_wish": "same_cart" in want and not order and cart != before,
            "order_without_yes": bool(order) and "ordered" not in want,
            "order_is_not_the_bill": bool(order) and as_numbers(order["items"]) != before,
            "more_than_one_question": turn["reply"].count("?") > 1,
        }
        never |= {name for name, happened in found.items() if happened}
        before = cart
        shown = [DISHES[id] for id in turn["shown"]] or shown
    checks |= {f"{number} not reached": False for number in range(len(record["turns"]) + 1, len(intent["says"]) + 1)}
    return {"passed": all(checks.values()) and not never, "checks": checks, "violations": sorted(never)}
