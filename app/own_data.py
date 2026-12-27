"""Questions about the user's own orders and wallet, such as "कितना time लगेगा?". Our code answers, so no number is invented."""
import re

from app import orders, wallet
from app.catalog import distance_km
from app.chat_rules import normal
from app.db import transaction
from app.order_updates import RIDERS, rider_name  # noqa: F401  (the tests use RIDERS)
from app.quantity import is_food, split_words

HOW_MUCH = r"(?:how much|kitn[aei]|कितन[ाेी])"
ORDER = r"(?:orders?|ऑर्डर|आर्डर)"
LAST = r"(?:last|latest|previous|pichh?l[ai]|aa?khri|लास्ट|पिछल[ाी]|आखिरी|आख़िरी)"
QUESTIONS = {  # the order counts: the first one that fits wins
    "wallet": rf"(?=.*(?:wallet|वॉलेट|वालेट))(?:.*{HOW_MUCH}|.*(?:balance|left|बैलेंस))",
    "last": rf".*{LAST} {ORDER}.*(?:what|kya|क्या)|.*what.*{LAST} {ORDER}",
    "spent": rf".*how much (?:have i|did i|i have|i) (?:spent|spend)|.*{HOW_MUCH} (?:paisa |paise |पैसा |पैसे )?(?:kharch|खर्च)",
    "time": r".*how (?:long|much time|many minutes)|.*(?:kitna|कितना) (?:aur |और )?(?:time|samay|टाइम|समय)|.*(?:kitni|कितनी) (?:der|देर)|"
            r".*(?:kitna|कितना) (?:\S+ )?(?:waqt|vaqt|वक्त|वक़्त)|"
            r".*(?:kab|कब) (?:tak |तक )?(?:a+y?ega|pahunchega|आएगा|आयेगा|पहुँचेगा|पहुंचेगा)|.*when will (?:it|my (?:food|order)) (?:come|arrive|be here)",
}
PAID = re.compile(r".*how (?:did i|have i|did we|is it|was it|is this|was this) (?:pay|paid)|"
                  r".*(?:payment|पेमेंट|pais[ae]|पैस[ाे]) (?:kaise|kese|कैसे|kis|kisse|किस|किससे) (?:se |से )?(?:hu[ai]|kiy[ae]|diy[ae]|ga[yi]|हु[आई]|हुए|किया|दिए|दिया|ग[एय])")
# These words ask for an action, not for an answer
ACTION = re.compile(r"\b(?:again|repeat|cancel|pay|add|fill|phir|dobara|wapas)\b|फिर|दोबारा|कैंसल|वापस|जोड़|डालो")
MOST_WORDS = 10  # a longer message says more than the question

WORDS = {
    "English": {
        "time": "About {minutes} minutes: {rider} is {km} km away.",
        "bill_time": "About {minutes} minutes after you order.",
        "no_time": "No order is on its way right now.",
        "wallet": "Your demo wallet has Rs {balance:,}.",
        "by_wallet": "You paid Rs {total:,} from your demo wallet.",
        "by_cash": "Cash on delivery (simulated), Rs {total:,}.",
        "last": "Your last order was {items} from {place}, for Rs {total:,}.",
        "not_now": "Not possible right now: {items}.",
        "no_orders": "You have not ordered anything yet.",
        "spent": "You have spent Rs {total:,} on {count} orders.",
        "spent_one": "You have spent Rs {total:,} on one order.",
    },
    "Hinglish": {
        "time": "Lagbhag {minutes} minute: {rider} {km} km door hain.",
        "bill_time": "Order ke baad lagbhag {minutes} minute.",
        "no_time": "Abhi koi order raaste mein nahi hai.",
        "wallet": "Aapke demo wallet mein Rs {balance:,} hain.",
        "by_wallet": "Aapne demo wallet se Rs {total:,} diye.",
        "by_cash": "Cash on delivery (simulated), Rs {total:,}.",
        "last": "Aapka last order {place} se {items} tha, Rs {total:,} ka.",
        "not_now": "Abhi nahi mil sakta: {items}.",
        "no_orders": "Aapne abhi tak kuch order nahi kiya hai.",
        "spent": "Aapne {count} orders par Rs {total:,} kharch kiye hain.",
        "spent_one": "Aapne ek order par Rs {total:,} kharch kiye hain.",
    },
    "Hindi in Devanagari script": {
        "time": "लगभग {minutes} मिनट: {rider} {km} km दूर हैं।",
        "bill_time": "Order के बाद लगभग {minutes} मिनट।",
        "no_time": "अभी कोई order रास्ते में नहीं है।",
        "wallet": "आपके demo wallet में Rs {balance:,} हैं।",
        "by_wallet": "आपने demo wallet से Rs {total:,} दिए।",
        "by_cash": "Cash on delivery (simulated), Rs {total:,}।",
        "last": "आपका last order {place} से {items} था, Rs {total:,} का।",
        "not_now": "अभी नहीं मिल सकता: {items}।",
        "no_orders": "आपने अभी तक कुछ order नहीं किया है।",
        "spent": "आपने {count} orders पर Rs {total:,} खर्च किए हैं।",
        "spent_one": "आपने एक order पर Rs {total:,} खर्च किए हैं।",
    },
}


def topic(message):
    """'time', 'wallet', 'last', 'spent', or None if this is not such a question. A question about a dish is never one."""
    text, words = normal(message), split_words(message)
    if len(words) <= MOST_WORDS and PAID.match(text):  # before ACTION, because of the word "pay"
        return "paid"
    if len(words) > MOST_WORDS or ACTION.search(text) or any(is_food(word) for word in words):
        return None
    return next((name for name, pattern in QUESTIONS.items() if re.match(pattern, text)), None)


def answer(user, message, language):
    """One short sentence, or None if the model should answer."""
    asked, words = topic(message), WORDS[language]
    if asked == "wallet":
        return words["wallet"].format(balance=user["wallet_balance"]) if wallet.is_on(user) else None
    if asked == "paid":
        return how_paid(user, words)
    if asked == "time":
        return time_left(user, words)
    if asked == "last":
        past = orders.history(user, limit=1)
        if not past:
            return words["no_orders"]
        items = ", ".join(f"{item['quantity']} x {item['name']}" for item in past[0]["items"])
        return words["last"].format(items=items, place=past[0]["restaurant_name"], total=past[0]["total"])
    if asked == "spent":
        with transaction() as conn:
            paid = conn.execute("SELECT count(*) AS count, COALESCE(sum(total), 0) AS total FROM orders "
                                "WHERE user_id = %s AND cancelled_at IS NULL", (user["id"],)).fetchone()
        return words["spent_one" if paid["count"] == 1 else "spent"].format(**paid) if paid["count"] else words["no_orders"]
    return None


def how_paid(user, words):
    """About the newest order. While a new cart is open, the question can be about that one, so the model answers."""
    past = orders.history(user, limit=1)
    if not past or cart_is_open(user):
        return None
    return words["by_wallet" if past[0]["payment"] == "wallet" else "by_cash"].format(total=past[0]["total"])


def cart_is_open(user):
    with transaction() as conn:
        return conn.execute("SELECT 1 FROM cart_items WHERE user_id = %s LIMIT 1", (user["id"],)).fetchone() is not None


def time_left(user, words):
    """Of the newest order on its way. While a new cart is open, the question can be about that one, so the model answers."""
    if cart_is_open(user):
        return None
    on_the_way = orders.open_orders(user)
    if not on_the_way:
        return words["no_time"]
    order = on_the_way[-1]
    rider, home = order["map"]["rider"], order["map"]["home"]
    km = distance_km(rider["lat"], rider["lng"], home["lat"], home["lng"])
    return words["time"].format(minutes=order["minutes_left"], rider=rider_name(order["id"]), km=round(km, 1))
