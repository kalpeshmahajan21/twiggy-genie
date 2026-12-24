"""The food safety rules. Every search, menu and cart uses these same functions."""
from app.errors import ServiceError

KNOWN_ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}

# Everyday words, in the singular, for the seven allergens in the dataset.
ALLERGEN_WORDS = {
    "groundnut": ["peanut"], "nut": ["peanut", "tree_nut"],
    "cashew": ["tree_nut"], "almond": ["tree_nut"], "walnut": ["tree_nut"], "pistachio": ["tree_nut"],
    "milk": ["dairy"], "lactose": ["dairy"], "wheat": ["gluten"], "soya": ["soy"],
    "prawn": ["shellfish"], "shrimp": ["shellfish"], "crab": ["shellfish"], "lobster": ["shellfish"],
}


def clean_allergens(words):
    """Turn ["Peanuts", "milk"] into ["dairy", "peanut"]. Unknown words are kept, not dropped."""
    result = set()
    for word in words:
        word = word.strip().lower().replace(" ", "_").replace("-", "_")
        singular = word.removesuffix("s")
        if singular in ALLERGEN_WORDS:
            result.update(ALLERGEN_WORDS[singular])
        elif singular in KNOWN_ALLERGENS:
            result.add(singular)
        elif word:
            result.add(word)
    return sorted(result)


def blocked_reasons(user, dish):
    """Return every reason this user must not get this dish. An empty list means it is safe."""
    reasons = []

    if user["diet"] == "veg" and dish["veg_type"] != "veg":
        reasons.append("not vegetarian")
    if user["diet"] == "eggetarian" and dish["veg_type"] == "nonveg":
        reasons.append("contains meat or seafood")
    if user["diet"] == "jain" and not (dish["veg_type"] == "veg" and dish["jain_friendly"]):
        reasons.append("not Jain-friendly")

    if user["allergens"] and dish["allergens"] is None:
        reasons.append("allergen information is missing")
    for allergen in user["allergens"]:
        if allergen not in KNOWN_ALLERGENS:
            reasons.append(f"cannot check for your allergen: {allergen}. "
                           f"We only have data for {', '.join(sorted(KNOWN_ALLERGENS))}")
        elif allergen in (dish["allergens"] or []):
            reasons.append(f"contains your allergen: {allergen}")

    return reasons


def check_can_order(user, dish, restaurant):
    """Stop with an error unless this user may order this dish from this restaurant now."""
    reasons = blocked_reasons(user, dish)
    if reasons:
        raise ServiceError("blocked_dish", f"{dish['name']} is blocked for you: {', '.join(reasons)}")
    if not restaurant["is_open"]:
        raise ServiceError("restaurant_closed", f"{restaurant['name']} is closed")
    if restaurant["city"] != user["city"]:
        raise ServiceError("too_far", f"{restaurant['name']} is in {restaurant['city']}, not {user['city']}")
