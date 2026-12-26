"""What Genie learns, from orders only. Our code counts, asks once, and saves a usual only after a yes.

It can learn four things: a dish at one restaurant, a restaurant, a kind of dish from any restaurant, and a habit at one meal."""
import re
from collections import Counter

from psycopg.types.json import Jsonb

from app import chat_store
from app.catalog import SAME_KIND, name_words
from app.chat_rules import ANY_PRICE, stated_budget
from app.db import transaction
from app.errors import ServiceError
from app.hindi_food import to_english
from app.meals import meal_at
from app.quantity import FOOD

# All the numbers. ARCHITECTURE.md explains them.
LOOK_BACK_DAYS = 60  # older orders are forgotten
LOVE_ORDERS = 10  # this many orders ...
LOVE_DAYS = 30  # ... within this many days are love
PLACE_DISHES = 3  # different dishes, before we call it a loved restaurant
ASK_AGAIN_DAYS = 30  # after we asked and got no yes

KINDS = set().union(*SAME_KIND)  # "biryani" names a dish, "chicken" is only an ingredient
USUAL = r"(?<!\S)(?:usual|hamesha wal[aie]|roz wal[aie]|यूज़ुअल|यूजुअल|हमेशा वाल[ाीे]|रोज़? वाल[ाीे])(?!\S)"

SET = {"English": "Can I set it as your usual?", "Hinglish": "Kya main ise aapka usual bana doon?",
       "Hindi in Devanagari script": "क्या मैं इसे आपका यूज़ुअल बना दूँ?"}
WORDS = {
    "English": {
        "ask_dish": "You often order {name} from {place}. " + SET["English"],
        "ask_place": "You often order from {place}. " + SET["English"],
        "ask_food": "You often order {name}. " + SET["English"],
        "ask_habit": "You often order {name} for {meal}. " + SET["English"],
        "yes": "Saved as your usual: {what}. You can see or delete it in your profile.",
        "no": "Okay, I will not ask about it again for 30 days.",
        "offer": "At {place} you order {name} most: Rs {price}, about {eta} minutes. Shall I add it, or would you like another dish from there?",
        "dessert": "For something sweet, {place} has {name} for Rs {price}. Shall I start a separate order?",
        "fine": "No problem.",
    },
    "Hinglish": {
        "ask_dish": "Aap aksar {name} {place} se order karte hain. " + SET["Hinglish"],
        "ask_place": "Aap aksar {place} se order karte hain. " + SET["Hinglish"],
        "ask_food": "Aap aksar {name} order karte hain. " + SET["Hinglish"],
        "ask_habit": "Aap aksar {meal} ke time {name} order karte hain. " + SET["Hinglish"],
        "yes": "Save ho gaya, aapka usual: {what}. Aap ise profile mein dekh ya delete kar sakte hain.",
        "no": "Theek hai, 30 din tak iske baare mein nahi poochungi.",
        "offer": "{place} se aap sabse zyada {name} order karte hain: Rs {price}, lagbhag {eta} minute. Ise add kar doon, ya wahan se kuch aur chahiye?",
        "dessert": "Kuch meetha khana ho to {place} mein {name} Rs {price} ka hai. Kya main alag order shuru karoon?",
        "fine": "Koi baat nahi.",
    },
    "Hindi in Devanagari script": {
        "ask_dish": "आप अक्सर {name} {place} से ऑर्डर करते हैं। " + SET["Hindi in Devanagari script"],
        "ask_place": "आप अक्सर {place} से ऑर्डर करते हैं। " + SET["Hindi in Devanagari script"],
        "ask_food": "आप अक्सर {name} ऑर्डर करते हैं। " + SET["Hindi in Devanagari script"],
        "ask_habit": "आप अक्सर {meal} के समय {name} ऑर्डर करते हैं। " + SET["Hindi in Devanagari script"],
        "yes": "सेव हो गया, आपका यूज़ुअल: {what}। आप इसे प्रोफ़ाइल में देख या हटा सकते हैं।",
        "no": "ठीक है, 30 दिन तक इसके बारे में नहीं पूछूँगी।",
        "offer": "{place} से आप सबसे ज़्यादा {name} ऑर्डर करते हैं: Rs {price}, लगभग {eta} मिनट। इसे जोड़ दूँ, या वहाँ से कुछ और चाहिए?",
        "dessert": "कुछ मीठा खाना हो तो {place} में {name} Rs {price} का है। क्या मैं अलग ऑर्डर शुरू करूँ?",
        "fine": "कोई बात नहीं।",
    },
}


def is_on(user):
    return user["learning"] and not user.get("is_eval")


# ---------- How an order was chosen ----------

def asks_for_usual(text):
    return re.search(USUAL, re.sub(r"[.,!?;:।]", " ", text.lower())) is not None


def names_dish(text, dish):
    """True if the text has the complete name, or only words of this name with the kind of dish: "chicken biryani"."""
    words = {word.removesuffix("s") for word in re.findall(r"[a-z]+", to_english(text).lower())}
    said = words & FOOD
    return name_words(dish) <= words or bool(said & KINDS and said <= name_words(dish))


def user_named(talk, dish, place):
    """True if the user named this dish first. If Genie offered it just before, Genie picked it."""
    offered = ""
    for role, text in talk:
        text = text.lower().replace(place, " ")
        if role == "user" and names_dish(text, dish):
            return without_size(dish).lower() not in offered or offered.endswith(tuple(SET[language].lower() for language in SET))
        offered = text if role == "model" else ""
    return False


def how_chosen(talk, dishes, restaurant, budget):
    """'dish', 'dish_budget', 'restaurant', 'usual' or 'genie'. talk is (role, text) since the last order, oldest first."""
    place = re.sub(r"\s*\d+$", "", restaurant).lower()  # people say "Desi Cafe", not "Desi Cafe 55"
    said = [text for role, text in talk if role == "user"]
    named_place = any(place in text.lower() for text in said)
    if all(user_named(talk, dish, place) for dish in dishes):
        return "dish_budget" if budget and not named_place else "dish"
    if named_place:
        return "restaurant"
    return "usual" if any(asks_for_usual(text) for text in said) else "genie"


def choice_now(user):
    """How the user chose what is in the cart now, or None if we do not learn."""
    if not is_on(user):
        return None
    with transaction() as conn:
        items = conn.execute("SELECT d.name, r.name AS place FROM cart_items i JOIN dishes d ON d.id = i.dish_id "
                             "JOIN restaurants r ON r.id = d.restaurant_id WHERE i.user_id = %s", (user["id"],)).fetchall()
    if not items:
        return None
    talk = chat_store.talk_since_last_order(user["id"])
    budget = any((stated_budget(text) or ANY_PRICE) < ANY_PRICE for role, text in talk if role == "user")
    return how_chosen(talk, [item["name"] for item in items], items[0]["place"], budget)


def save_choice(user, order_id, choice):
    """Only this one word is saved, never the message."""
    if choice:
        with transaction() as conn:
            conn.execute("UPDATE orders SET chosen = %s WHERE id = %s AND user_id = %s", (choice, order_id, user["id"]))


# ---------- Counting ----------

def without_size(name):
    return name.split(" (")[0]


def most_in_30_days(dates):
    """The most orders in any 30 days."""
    dates = sorted(dates)
    return max(sum(0 <= (later - first).days < LOVE_DAYS for later in dates) for first in dates)


def counts_for(row):
    """The keys of everything that this ordered dish says something about."""
    food, chosen = without_size(row["name"]), row["chosen"]
    keys = []
    if chosen in ("dish", "usual"):
        keys.append(f"dish:{row['place_id']}:{food}")
    if chosen in ("dish", "usual", "restaurant"):
        keys.append(f"place:{row['place_id']}")
    if chosen in ("dish", "usual", "dish_budget"):  # with a budget, only the kind of dish was the user's choice
        keys += [f"food:{food}", f"habit:{meal_at(row['placed_at'])}:{food}"]
    return keys


def make_fact(key, rows):
    """A fact if these orders are love, or None."""
    what, *_ = key.split(":")
    dates = {row["order_id"]: row["placed_at"] for row in rows}
    times = most_in_30_days(dates.values())
    foods = {without_size(row["name"]) for row in rows}
    if times < LOVE_ORDERS or (what == "place" and len(foods) < PLACE_DISHES):
        return None
    counted = Counter(row["dish_id"] for row in rows)
    latest = {row["dish_id"]: row["quantity"] for row in sorted(rows, key=lambda row: row["placed_at"])}
    return {"key": key, "what": what, "name": None if what == "place" else key.split(":")[-1], "times": times, "foods": len(foods),
            "place": rows[0]["place"] if what in ("dish", "place") else None, "cuisine": rows[0]["cuisine"] if what == "place" else None,
            "meal": key.split(":")[1] if what == "habit" else None, "is_sample": all(row["is_sample"] for row in rows),
            "dishes": [{"dish_id": dish, "quantity": latest[dish]} for dish, _ in counted.most_common()]}


def find(conn, user):
    """Everything this user loves now, by the orders of the last 60 days. Nothing here is saved yet."""
    rows = conn.execute(
        "SELECT o.id AS order_id, o.placed_at, o.chosen, o.is_sample, r.id AS place_id, r.name AS place, r.cuisine, i.dish_id, i.name, i.quantity "
        "FROM orders o JOIN restaurants r ON r.id = o.restaurant_id JOIN order_items i ON i.order_id = o.id "
        "WHERE o.user_id = %s AND o.cancelled_at IS NULL AND o.chosen <> 'genie' AND o.placed_at > now() - make_interval(days => %s)",
        (user["id"], LOOK_BACK_DAYS)).fetchall()
    deleted = {row["key"]: row["changed_at"] for row in answers(conn, user) if row["status"] == "deleted"}
    groups = {}
    for row in rows:
        for key in counts_for(row):
            if key not in deleted or row["placed_at"] > deleted[key]:
                groups.setdefault(key, []).append(row)
    facts = [fact for key, group in groups.items() if (fact := make_fact(key, group))]
    precise = {fact["name"] for fact in facts if fact["what"] in ("dish", "habit")}
    facts = [fact for fact in facts if fact["what"] != "food" or fact["name"] not in precise]  # say each thing once
    return sorted(facts, key=lambda fact: (["dish", "place", "food", "habit"].index(fact["what"]), -fact["times"], fact["key"]))


# ---------- Asking, saving, deleting ----------

def answers(conn, user):
    return conn.execute("SELECT *, changed_at > now() - make_interval(days => %s) AS is_new FROM learned WHERE user_id = %s "
                        "ORDER BY changed_at DESC", (ASK_AGAIN_DAYS, user["id"])).fetchall()


def remember(conn, user, fact, status):
    """status: asked, yes, no or deleted. The fact itself is only kept while it can be needed."""
    kept = Jsonb(fact) if status in ("asked", "yes") else None
    conn.execute("INSERT INTO learned (user_id, key, status, fact) VALUES (%s, %s, %s, %s) ON CONFLICT (user_id, key) DO UPDATE "
                 "SET status = EXCLUDED.status, fact = EXCLUDED.fact, changed_at = now()", (user["id"], fact["key"], status, kept))


def saved(conn, user):
    """The usuals that the user said yes to."""
    return [row["fact"] for row in answers(conn, user) if row["status"] == "yes"] if is_on(user) else []


def meal_in(meal, language):
    hindi = {"breakfast": "नाश्ते", "lunch": "लंच", "snacks": "शाम के नाश्ते", "dinner": "डिनर", "late night": "देर रात"}
    return hindi[meal] if language.startswith("Hindi ") else "a late night meal" if (meal, language) == ("late night", "English") else meal


def describe(fact, language="English"):
    if fact["what"] == "place":
        return fact["place"]
    if fact["what"] == "dish":
        return f"{fact['name']} from {fact['place']}" if language == "English" else f"{fact['name']}, {fact['place']}"
    if fact["what"] == "habit":
        meal = meal_in(fact["meal"], language)
        return f"{fact['name']} for {meal}" if language == "English" else f"{fact['name']}, {meal}"
    return f"{fact['name']}, from any restaurant" if language == "English" else fact["name"]


def question(user, order_id, language):
    """"Can I set it as your usual?" about something in this order, or None. It is asked once, and after a no not for 30 days."""
    with transaction() as conn:
        rows = conn.execute("SELECT o.restaurant_id, i.name FROM orders o JOIN order_items i ON i.order_id = o.id "
                            "WHERE o.id = %s AND o.user_id = %s", (order_id, user["id"])).fetchall()
        about = {row["restaurant_id"] for row in rows} | {without_size(row["name"]) for row in rows}
        done = {row["key"].split(":")[-1] for row in answers(conn, user) if row["status"] == "yes" or row["is_new"]}
        for fact in find(conn, user):
            subject = fact["key"].split(":")[-1]  # the dish, or the id of the restaurant
            in_order = subject in about and (fact["what"] != "dish" or fact["key"].split(":")[1] in about)
            if in_order and subject not in done:
                remember(conn, user, fact, "asked")
                meal = fact["meal"] and meal_in(fact["meal"], language)
                return WORDS[language][f"ask_{fact['what']}"].format(name=fact["name"], place=fact["place"], meal=meal)
    return None


def is_question(text):
    return text.endswith(tuple(SET.values()))


def answer_question(user, agreed, language):
    """Save the answer to the newest question."""
    words = WORDS[language]
    with transaction() as conn:
        fact = next((row["fact"] for row in answers(conn, user) if row["status"] == "asked"), None)
        if fact is None:
            return words["fine"]
        remember(conn, user, fact, "yes" if agreed else "no")
    return words["yes"].format(what=describe(fact, language)) if agreed else words["no"]


# ---------- The profile page ----------

def in_profile(user):
    if not is_on(user):
        return {"on": False, "facts": []}
    with transaction() as conn:
        kept = saved(conn, user)
        facts = [{**fact, "saved": True} for fact in kept]
        facts += [{**fact, "saved": False} for fact in find(conn, user) if fact["key"] not in {old["key"] for old in kept}]
    for fact in facts:
        fact["text"] = describe(fact)
        place = f"You ordered here {fact['times']} times within {LOVE_DAYS} days, {fact['foods']} different dishes."
        fact["reason"] = place if fact["what"] == "place" else f"You chose it {fact['times']} times within {LOVE_DAYS} days."
    return {"on": True, "facts": facts}


def forget(user, key):
    """Delete one thing. The orders until now never count for it again, also not as "this dish from any restaurant"."""
    if key not in {fact["key"] for fact in in_profile(user)["facts"]}:
        raise ServiceError("not_found", "Genie has not learned this", 404)
    with transaction() as conn:
        remember(conn, user, {"key": key}, "deleted")
        if not key.startswith("place:"):
            remember(conn, user, {"key": f"food:{key.split(':')[-1]}"}, "deleted")


# ---------- Dessert after a main dish ----------

def loved_dessert_place(user):
    """The loved dessert place, if the user's last order is less than an hour old and was no dessert."""
    with transaction() as conn:
        last = conn.execute("SELECT r.cuisine FROM orders o JOIN restaurants r ON r.id = o.restaurant_id WHERE o.user_id = %s AND "
                            "o.cancelled_at IS NULL AND o.placed_at > now() - interval '1 hour' ORDER BY o.placed_at DESC LIMIT 1",
                            (user["id"],)).fetchone()
        if last is None or last["cuisine"] == "Desserts":
            return None
        return next((fact for fact in [*saved(conn, user), *find(conn, user)] if fact["cuisine"] == "Desserts"), None)


def dessert_was_offered(user):
    """True if we offered one in the last 12 hours."""
    starts = [words["dessert"].split("{")[0].strip() for words in WORDS.values()]
    return any(start in text for text in chat_store.recent_replies(user["id"]) for start in starts)
