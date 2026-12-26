"""What Genie says when the dish exists but this user cannot have it now, or when the city does not have it.

Our code writes this, because the model said things like "the exact name is not available" and guessed prices."""

WORDS = {
    "English": {
        "gone": "Sorry, {dish} is not available right now.",
        "unsafe": "Sorry, no {dish} here fits your diet and allergies.",
        "over": "Sorry, there is no {dish} for Rs {limit} or less. The lowest price is Rs {cheapest}.",
        "instead": " Would you like {name} instead?",
        "replaced": "I removed your old cart: {items}.\n",
        "kept": "Still in your cart from before: {items}.\n",
    },
    "Hinglish": {
        "gone": "Sorry, abhi {dish} nahi mil raha.",
        "unsafe": "Sorry, yahan koi {dish} aapki diet aur allergies ke hisaab se nahi hai.",
        "over": "Sorry, Rs {limit} tak {dish} nahi mil raha. Sabse kam Rs {cheapest} ka hai.",
        "instead": " Uski jagah {name} dekhenge?",
        "replaced": "Purana cart hata diya: {items}.\n",
        "kept": "Cart mein pehle se hai: {items}.\n",
    },
    "Hindi in Devanagari script": {
        "gone": "Sorry, अभी {dish} नहीं मिल रहा।",
        "unsafe": "Sorry, यहाँ कोई {dish} आपकी diet और allergies के हिसाब से नहीं है।",
        "over": "Sorry, Rs {limit} तक {dish} नहीं मिल रहा। सबसे कम Rs {cheapest} का है।",
        "instead": " उसकी जगह {name} देखेंगे?",
        "replaced": "पुराना cart हटा दिया: {items}।\n",
        "kept": "Cart में पहले से है: {items}।\n",
    },
}


def text(result, dish, language):
    """The sentence for this search result, or "" if the dish was found or if we have nothing useful to say.

    result["pick"] is the best close dish, which passed every check for this user."""
    words, pick, over = WORDS[language], result["pick"], result["over_limit"]
    if not (over or pick and (result["similar"] or result["close_dishes"])):
        return ""
    removed = result["removed"] or {}
    if over:
        reason = words["over"].format(dish=dish.title(), **over)
    elif (removed.get("diet") or removed.get("allergen")) and not removed["closed"]:
        reason = words["unsafe"].format(dish=dish.title())
    else:
        reason = words["gone"].format(dish=dish.title())
    return reason + (words["instead"].format(name=pick["name"]) if pick else "")


def about_old_cart(items, was_replaced, language):
    names = ", ".join(f"{item['quantity']} x {item['name']}" for item in items)
    return WORDS[language]["replaced" if was_replaced else "kept"].format(items=names)
