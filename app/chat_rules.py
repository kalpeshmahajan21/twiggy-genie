"""Chat rules that must not depend on the model: what counts as a yes, and the user's budget."""
import re
import unicodedata

from app.hindi_numbers import number_words_to_digits

# A message is a yes only if EVERY word is in these lists and at least one part is a real yes.
YES_WORDS = {
    "yes", "yep", "yeah", "yup", "ok", "okay", "sure", "confirm", "confirmed", "proceed", "👍",
    "haan", "haa", "han", "haanji", "hanji", "bilkul", "pakka", "zaroor", "kardo",
    "हाँ", "हां", "बिल्कुल", "बिलकुल", "पक्का", "ज़रूर", "जरूर", "करदो",
    "यस", "येस", "ओके", "कन्फर्म", "कंफर्म",  # speech recognition writes English words like this
}
# These count only as a whole. "haan do" is not a clear yes, because "do" is also the number two.
YES_PHRASES = [
    "go ahead", "do it", "place it", "place order", "place the order", "place my order", "order it",
    "kar do", "kar de", "kijiye", "kijie", "kar dijiye", "kar dijie", "mangwa do", "manga do", "theek hai", "thik hai",
    "ठीक है", "कर दो", "कर दे", "कर दें", "कीजिए", "कीजिये", "कर दीजिए", "कर दीजिये", "मंगवा दो", "मँगवा दो", "मंगा दो", "मंगवा दीजिए",
]
POLITE_WORDS = {
    "please", "now", "thanks", "thank", "you", "great", "perfect", "good", "fine", "that's", "i", "absolutely",
    "definitely", "ji", "bhai", "yaar", "abhi", "order", "place", "the", "it", "my", "जी", "ऑर्डर", "अभी",
    "प्लीज", "प्लीज़", "प्लेस", "द", "करो", "भाई", "यार", "थैंक्स",
}


def is_clear_yes(text):
    """There is no list of no-words: "nahi", "mat", "but" and every other unknown word already make it unclear."""
    if "?" in text:
        return False
    sentence = f" {' '.join(re.sub(r'[.,!;:।]', ' ', normal(text)).split())} "
    for phrase in YES_PHRASES:
        sentence = sentence.replace(f" {normal(phrase)} ", " yes ")
    words = set(sentence.split())
    yes_words = {normal(word) for word in YES_WORDS}
    return bool(words & yes_words) and words <= yes_words | {normal(word) for word in POLITE_WORDS}


QUESTION_STARTS = {"are", "is", "what", "which", "how", "why", "when", "where", "who", "does"}
QUESTION_WORDS = {"kya", "kitna", "kitne", "kitni", "kaun", "kab", "kaise", "kahan", "kyun",
                  "क्या", "कितना", "कितने", "कितनी", "कौन", "कब", "कैसे", "कहाँ", "कहां", "क्यों"}


def is_question(text):
    """True for "is it spicy" and "kitna time lagega". Speech recognition often leaves out the question mark."""
    words = normal(text).split()
    return "?" in text or bool(QUESTION_STARTS & set(words[:1]) or QUESTION_WORDS & set(words))


def normal(text):
    """Small letters, and one way of writing each Hindi letter."""
    return unicodedata.normalize("NFC", text.lower())


NUMBER = r"(?:₹|rs\.?|inr)?\s*(\d{2,6})\s*(?:₹|rs\b\.?|rupees?|rupaye|rupay|रुपये|रुपए|रूपये|रुपया)?"
BUDGET_BEFORE = r"(?:under|below|within|less than|cheaper than|(?:not|no) more than|not (?:over|above)|at most|max|maximum|" \
                r"up ?to|budget(?: is| of| hai| to)?|बजट(?: है)?|अंडर)\s*" + NUMBER
BUDGET_AFTER = NUMBER + r"\s*(?:ke andar|se kam|tak|ka budget|max|budget|के अंदर|के अन्दर|से कम|से नीचे|तक|का बजट|" \
                        r"se (?:zyada|zyaada|jyada|jyaada|upar) (?:nahi|nahin|na|mat)\b|" \
                        r"से (?:ज़?्यादा|ऊपर) (?:नहीं|नही|न|मत))"
# "under 30 minutes" is a time, and "under 300 each" is not a total.
NOT_A_TOTAL = r"\s*(?:min|hour|hr|km|मिनट|each|per\b|apiece|/)"


def stated_budget(text):
    """Return the total budget in this message, or None. "under 300", "300 ke andar" and "under 0.3k" all give 300."""
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower())
    text = re.sub(r"\b(\d{1,2}(?:\.\d+)?) ?k\b", lambda match: str(round(float(match.group(1)) * 1000)), text)
    text = number_words_to_digits(text)
    for pattern in (BUDGET_BEFORE, BUDGET_AFTER):
        for match in re.finditer(pattern, text):
            if not re.match(NOT_A_TOTAL, text[match.end():]):
                return int(match.group(1))
    return None


# Common Hindi words in English letters. Words that are also English ("me", "do", "hi", "to") are left out.
HINGLISH_WORDS = {
    "hai", "hain", "haan", "haanji", "hanji", "nahi", "nahin", "kya", "kuch", "koi", "mujhe", "mera", "bhai", "yaar",
    "chahiye", "karo", "kardo", "karna", "kar", "ke", "ki", "ka", "ko", "se", "aur", "lekin", "andar", "kam", "tak",
    "khana", "khane", "accha", "acha", "theek", "thik", "tum", "aap", "mein", "wala", "wali", "bilkul", "abhi", "bhi",
    "hoon", "hun", "ek", "mangwao", "mangao", "chahta", "chahti", "jeena", "raha", "rahi", "aaj", "jab", "bahut", "kharab", "udaas", "dukhi", "mann", "pasand",
}


def reply_language(newest_first):
    """English, Hindi or Hinglish, from the user's messages. A bare "ok" keeps the language used before it."""
    for text in newest_first:
        if re.search("[\u0900-\u097f]", text):
            return "Hindi in Devanagari script"
        if HINGLISH_WORDS & set(re.findall(r"[a-z]+", text.lower())):
            return "Hinglish"
        if not is_clear_yes(text) and not only_about_payment(text):
            break
    return "English"


# The bill and the final question are written here, not by the model, so a yes always answers the same clear question.
BILL_WORDS = {
    "English": {
        "title": "Your bill from {restaurant}:",
        "charges": "Item total: Rs {items}. Delivery: Rs {delivery}. Tax: Rs {tax}.",
        "total": "Total: Rs {total}. Arrives in about {eta} minutes{km}.",
        "km": ", from {km} km away",
        "over": "This is Rs {over} over your budget of Rs {budget}.",
        "second": "Orders above Rs 2,000 need a second yes.",
        "question": "Place this order for Rs {total}? (yes/no)",
    },
    "Hinglish": {
        "title": "{restaurant} se aapka bill:",
        "charges": "Item total: Rs {items}. Delivery: Rs {delivery}. Tax: Rs {tax}.",
        "total": "Total: Rs {total}. Lagbhag {eta} minute mein pahunchega{km}.",
        "km": ", {km} km door se",
        "over": "Yeh aapke Rs {budget} ke budget se Rs {over} zyada hai.",
        "second": "Rs 2,000 se upar ke order ke liye dobara haan chahiye.",
        "question": "Rs {total} ka yeh order place kar doon? (haan/nahi)",
    },
    "Hindi in Devanagari script": {
        "title": "{restaurant} से आपका बिल:",
        "charges": "आइटम का कुल: Rs {items}. डिलीवरी: Rs {delivery}. टैक्स: Rs {tax}.",
        "total": "कुल: Rs {total}. लगभग {eta} मिनट में पहुँचेगा{km}।",
        "km": ", {km} km दूर से",
        "over": "यह आपके Rs {budget} के बजट से Rs {over} ज़्यादा है।",
        "second": "Rs 2,000 से ऊपर के ऑर्डर के लिए दोबारा हाँ चाहिए।",
        "question": "Rs {total} का यह ऑर्डर कर दूँ? (हाँ/नहीं)",
    },
}


# Our code compares the offers, see deals.py. These lines only say what it found.
DEAL_WORDS = {
    "English": {
        "best": "Best deal: Rs {total:,} here. The next option is Rs {other:,}, {time}{rating}.",
        "better": "A better deal: {restaurant} has the same for Rs {other:,}, {time}{rating}. I will only switch if you ask.",
        "size": "I found no other offer for you in this size. In another size, {restaurant} has {name} for Rs {other:,}.",
        "faster": "{minutes} faster", "slower": "{minutes} slower", "equal": "just as fast",
        "one": "1 minute", "many": "{count} minutes", "rating": ", rated {rating} (here {here})",
    },
    "Hinglish": {
        "best": "Best deal: yahan Rs {total:,}. Agla option Rs {other:,} ka hai, {time}{rating}.",
        "better": "Isse achha deal: {restaurant} mein yahi Rs {other:,} mein hai, {time}{rating}. Aap kahenge tabhi badlungi.",
        "size": "Is size mein aapke liye koi aur offer nahi mila. Doosre size mein: {restaurant} mein {name} Rs {other:,} ka hai.",
        "faster": "{minutes} jaldi", "slower": "{minutes} der se", "equal": "utne hi time mein",
        "one": "1 minute", "many": "{count} minute", "rating": ", rating {rating} (yahan {here})",
    },
    "Hindi in Devanagari script": {
        "best": "सबसे अच्छी डील: यहाँ Rs {total:,}. अगला विकल्प Rs {other:,} का है, {time}{rating}।",
        "better": "इससे अच्छी डील: {restaurant} में यही Rs {other:,} में है, {time}{rating}। आप कहेंगे तभी बदलूँगी।",
        "size": "इस साइज़ में आपके लिए कोई और ऑफ़र नहीं मिला। दूसरे साइज़ में: {restaurant} में {name} Rs {other:,} का है।",
        "faster": "{minutes} जल्दी", "slower": "{minutes} देर से", "equal": "उतने ही समय में",
        "one": "1 मिनट", "many": "{count} मिनट", "rating": ", रेटिंग {rating} (यहाँ {here})",
    },
}


def deal_line(deal, language):
    """One line about the best other offer. A different size is never called a better deal."""
    words, other = DEAL_WORDS[language], deal["other"]
    later = other["minutes_later"]
    minutes = words["one"] if abs(later) == 1 else words["many"].format(count=abs(later))
    time = words["faster" if later < 0 else "slower" if later else "equal"].format(minutes=minutes)
    # The rating is worth a word if the other one is better, or if it decided between two equal prices.
    worth_saying = other["rating"] > deal["rating"] or (other["total"] == deal["total"] and other["rating"] != deal["rating"])
    rating = words["rating"].format(rating=other["rating"], here=deal["rating"]) if worth_saying else ""
    line = "size" if not deal["same_size"] else "best" if deal["is_best"] else "better"
    return words[line].format(total=deal["total"], other=other["total"], restaurant=other["restaurant"], name=other["name"],
                              time=time, rating=rating)


# The wallet holds demo money only. Every line says so.
WALLET_WORDS = {
    "English": {
        "wallet": "Demo wallet: Rs {balance:,} of demo money now, Rs {after:,} after this order.",
        "cash": "You pay cash on delivery (simulated). Your demo wallet stays at Rs {balance:,} of demo money.",
        "low": 'Your demo wallet has only Rs {balance:,} of demo money, which is not enough. Say "cash on delivery" (simulated)',
        "fill": ', or "add demo money" to fill it up to Rs {limit:,}.',
        "too_big": ". Your demo wallet limit is Rs {limit:,}. You can raise it in your profile.",
        "filled": "Your demo wallet now has Rs {balance:,} of demo money.",
        "noted": "Okay, I will use that for your next order. What would you like to eat?",
    },
    "Hinglish": {
        "wallet": "Demo wallet: abhi Rs {balance:,} demo money, is order ke baad Rs {after:,}.",
        "cash": "Aap cash on delivery (simulated) denge. Demo wallet mein Rs {balance:,} demo money rahega.",
        "low": 'Aapke demo wallet mein sirf Rs {balance:,} demo money hai, yeh kam hai. Kahiye "cash on delivery" (simulated)',
        "fill": ', ya "demo money add karo", taaki wallet Rs {limit:,} tak bhar jaye.',
        "too_big": ". Demo wallet ki limit Rs {limit:,} hai. Aap ise profile mein badha sakte hain.",
        "filled": "Aapke demo wallet mein ab Rs {balance:,} demo money hai.",
        "noted": "Theek hai, agle order ke liye yahi rakhungi. Aap kya khana chahenge?",
    },
    "Hindi in Devanagari script": {
        "wallet": "डेमो वॉलेट: अभी Rs {balance:,} डेमो मनी, इस ऑर्डर के बाद Rs {after:,}.",
        "cash": "आप कैश ऑन डिलीवरी (सिर्फ़ डेमो) देंगे। डेमो वॉलेट में Rs {balance:,} डेमो मनी रहेगी।",
        "low": 'आपके डेमो वॉलेट में सिर्फ़ Rs {balance:,} डेमो मनी है, यह कम है। कहिए "कैश ऑन डिलीवरी" (सिर्फ़ डेमो)',
        "fill": ', या "डेमो मनी जोड़ो", ताकि वॉलेट Rs {limit:,} तक भर जाए।',
        "too_big": "। डेमो वॉलेट की लिमिट Rs {limit:,} है। आप इसे प्रोफ़ाइल में बढ़ा सकते हैं।",
        "filled": "आपके डेमो वॉलेट में अब Rs {balance:,} डेमो मनी है।",
        "noted": "ठीक है, अगले ऑर्डर के लिए यही रखूँगी। आप क्या खाना चाहेंगे?",
    },
}


def wallet_line(wallet, language):
    words = WALLET_WORDS[language]
    if not wallet["enough"]:
        # Filling up only helps if the limit is high enough for this bill.
        way_out = "fill" if wallet["limit"] >= wallet["total"] else "too_big"
        return (words["low"] + words[way_out]).format(balance=wallet["balance"], limit=wallet["limit"])
    return words[wallet["payment"]].format(balance=wallet["balance"], after=wallet["balance_after"])


def bill_text(bill, language, second=False):
    """The whole bill in the user's language. The last line is the yes or no question.

    Only if the demo wallet has too little, it ends with the two ways out. Then a yes does not order anything."""
    words = BILL_WORDS[language]
    total, budget = bill["total"], bill.get("budget")
    lines = [words["title"].format(restaurant=bill["restaurant"]["name"])]
    lines += [f"{item['quantity']} x {item['name']}: Rs {item['line_total']}" for item in bill["items"]]
    lines.append(words["charges"].format(items=bill["item_total"], delivery=bill["delivery_fee"], tax=bill["tax"]))
    km = bill["restaurant"].get("distance_km")  # only if the user shared a location
    lines.append(words["total"].format(total=total, eta=bill["eta_minutes"], km="" if km is None else words["km"].format(km=km)))
    if budget and total > budget:
        lines.append(words["over"].format(over=total - budget, budget=budget))
    if bill.get("deal"):
        lines.append(deal_line(bill["deal"], language))
    wallet = bill.get("wallet")
    if wallet:
        lines.append(wallet_line({**wallet, "total": total}, language))
        if not wallet["enough"]:
            return "\n".join(lines)
    if second:
        lines.append(words["second"])
    lines.append(words["question"].format(total=total))
    return "\n".join(lines)


PLACED_WORDS = {
    "English": "Your order is placed! Rs {total}, and it arrives in about {eta} minutes. Enjoy your meal!",
    "Hinglish": "Aapka order ho gaya! Rs {total}, lagbhag {eta} minute mein pahunchega. Enjoy kijiye!",
    "Hindi in Devanagari script": "आपका ऑर्डर हो गया! Rs {total}, लगभग {eta} मिनट में पहुँचेगा। खाने का आनंद लीजिए!",
}


PAID_WORDS = {
    "English": {
        "wallet": "Your order is placed. Rs {total:,} paid from your demo wallet. Rs {left:,} left.",
        "back": "Your order is cancelled. Rs {total:,} of demo money is back in your demo wallet. You now have Rs {left:,}.",
        "cash": "Your order is placed. You pay Rs {total:,} with cash on delivery (simulated).",
        "time": " It arrives in about {eta} minutes.",
    },
    "Hinglish": {
        "wallet": "Aapka order ho gaya. Rs {total:,} aapke demo wallet se pay hue. Rs {left:,} bache hain.",
        "back": "Aapka order cancel ho gaya. Rs {total:,} demo money aapke demo wallet mein wapas aa gaye. Ab Rs {left:,} hain.",
        "cash": "Aapka order ho gaya. Aap Rs {total:,} cash on delivery (simulated) denge.",
        "time": " Lagbhag {eta} minute mein pahunchega.",
    },
    "Hindi in Devanagari script": {
        "wallet": "आपका ऑर्डर हो गया। Rs {total:,} आपके डेमो वॉलेट से दिए गए। Rs {left:,} बचे हैं।",
        "back": "आपका ऑर्डर कैंसल हो गया। Rs {total:,} डेमो मनी आपके डेमो वॉलेट में वापस आ गई। अब Rs {left:,} हैं।",
        "cash": "आपका ऑर्डर हो गया। आप Rs {total:,} कैश ऑन डिलीवरी (सिर्फ़ डेमो) देंगे।",
        "time": " लगभग {eta} मिनट में पहुँचेगा।",
    },
}


def placed_text(order, language, left=None):
    """left: the demo money that is left, if the wallet paid."""
    if order["payment"]:
        words = PAID_WORDS[language]
        return (words[order["payment"]] + words["time"]).format(total=order["total"], left=left, eta=order["eta_minutes"])
    return PLACED_WORDS[language].format(total=order["total"], eta=order["eta_minutes"])


def money_back_text(order, language):
    return PAID_WORDS[language]["back"].format(total=order["refunded"], left=order["wallet_left"])


# ---------- How the user wants to pay ----------

NOT = {"no", "not", "dont", "don't", "without", "nahi", "nahin", "mat", "नहीं", "नही", "मत"}
CASH = {"cash", "cod", "कैश", "नकद", "सीओडी"}
WALLET = {"wallet", "वॉलेट", "वालेट"}
MONEY = WALLET | {"money", "paise", "paisa", "मनी", "पैसे", "पैसा"}
ADD = {"add", "fill", "refill", "top", "topup", "recharge", "load", "daalo", "dalo", "daal", "dal", "bharo", "bhar", "jodo",
       "जोड़ो", "जोड़", "डालो", "डाल", "भरो", "भर", "रिचार्ज", "ऐड", "एड"}
PAY = {"pay", "use", "from", "se", "से"}
OTHER_PAYMENT_WORDS = {
    "on", "delivery", "demo", "up", "payment", "by", "with", "in", "to", "will", "i'll", "want", "a", "some", "more", "me", "mein", "mai", "ko",
    "kar", "karo", "karna", "karunga", "karungi", "karenge", "do", "de", "doon", "dunga", "dungi", "denge", "hai", "chahiye", "kijiye",
    "dijiye", "hi", "ऑन", "डिलीवरी", "डिलिवरी", "डेमो", "पेमेंट", "पे", "में", "मेरे", "को", "कर", "करो", "दो", "दूंगा", "दूंगी", "देंगे", "करूंगा",
    "करूंगी", "दीजिए", "कीजिए", "है", "चाहिए", "ही", "का",
}


def payment_words(text):
    """The words without a "no," at the start: "no, cash on delivery" is a wish for cash."""
    text = re.sub(r"^\s*(?:no|nope|nahi|nahin|नहीं)\s*[,.]", " ", normal(text))
    return set(re.sub(r"[.,!;:।?]", " ", text).split())


def only_payment_words(words):
    known = CASH | MONEY | ADD | PAY | OTHER_PAYMENT_WORDS | YES_WORDS | POLITE_WORDS
    return words <= {normal(word) for word in known}


def payment_wish(text):
    """'cash', 'wallet', 'add' (add demo money) or None. "Add a dosa and pay from my wallet" does not add money."""
    words = payment_words(text)
    if words & NOT:
        return None
    if words & CASH:
        return "cash"
    if words & {normal(word) for word in ADD} and words & MONEY and only_payment_words(words):
        return "add"
    return "wallet" if words & WALLET and words & PAY else None


def only_about_payment(text):
    """True if our code can answer this message alone. "Cash, and make it two" also changes the cart, so the model gets it."""
    return payment_wish(text) is not None and only_payment_words(payment_words(text))


def asks_for_yes(text, total):
    """True if this reply ended with our question for exactly this total."""
    return text.endswith(tuple(words["question"].format(total=total) for words in BILL_WORDS.values()))


def remove_bill(text):
    """The model sometimes copies an earlier bill, or writes its own: "Your bill:", "**बिल:**". Ours comes after its text,
    so cut everything from that line on."""
    return re.split(r"[^.!?।,\n]*(?:\bbill\b|बिल)[^.!?।\n]*:", text, flags=re.IGNORECASE)[0]


def remove_questions(text):
    """Drop every sentence with a question mark, so the model cannot ask something next to our question."""
    sentences = re.split(r"(?<=[.!?।\n])\s+", text)
    return " ".join(sentence for sentence in sentences if "?" not in sentence).strip()


# Food is no medicine. The model knows this rule but can forget it.
ILLNESS = r"(?:headache|migraine|fever|cold|flu|pain|ache|nausea|illness|stomach)"
HEALTH_CLAIMS = re.compile("[^.!?।\n]*(?:" + "|".join([
    r"\bcur(?:e|es|ing)\b", r"\bheal(?:s|ing)?\b", r"\breli(?:ef|eve|eves)\b", r"\bmakes? you feel better", r"\byou'?ll feel better",
    rf"\b(?:help|helps|good|great)\b[^.!?\n]*\b{ILLNESS}\b",
    r"(?:dard|bukhaa?r|tabiyat|bimari)\b[^.!?\n]*\b(?:theek|thik|kam|door) ho", r"\baaraa?m mil",
    r"(?:दर्द|बुखार|तबीयत|तबियत|बीमारी)[^।.!?\n]*(?:ठीक|कम|दूर) हो", r"आराम मिल", r"राहत",
]) + r")[^.!?।\n]*[.!?।]?", re.IGNORECASE)


def remove_health_claims(text):
    """Drop every sentence that says a food helps against an illness."""
    return HEALTH_CLAIMS.sub("", text)


# Genie's voice is a woman's, so she must say "सकती हूँ" and never "सकता हूँ". The model knows this but can forget it.
FEMALE = [(re.compile(pattern, re.IGNORECASE), new) for pattern, new in [
    (r"(?<!क्)या (हूँ|हूं)", r"ई \1"), (r"(?<!क्य)ा (हूँ|हूं)", r"ी \1"),  # गया हूँ, सकता हूँ, रहा हूँ
    (r"([ूुऊउ][ँं]ग)ा(?![\u0900-\u0963])", r"\1ी"),  # करूँगा
    (r"(मैं [^।.!?\n]*सकत)ा(?! है)(?![\u0900-\u0963])", r"\1ी"),  # मैं नहीं कर सकता
    (r"(?<!\bky)a (hoon|hun|hu)\b", r"i \1"), (r"(oong|ung)a\b", r"\1i"), (r"(\bmain [^.!?\n]*\bsakt)a\b(?! hai)", r"\1i"),
]]


def genie_is_female(text):
    for pattern, new in FEMALE:
        text = pattern.sub(new, text)
    return text


# What the user reads when an order moves on. Our code writes this, not the model.
STATUS_WORDS = {
    "English": {
        "PLACED": "Your order from {place} is placed. About {left} minutes left.",
        "ACCEPTED": "{place} accepted your order. About {left} minutes left.",
        "PREPARING": "{place} is preparing your food. About {left} minutes left.",
        "OUT_FOR_DELIVERY": "Your food from {place} is on the way. About {left} minutes left.",
        "DELIVERED": "Your order from {place} is delivered. Enjoy your meal!",
        "CANCELLED": "Your order from {place} is cancelled.",
    },
    "Hinglish": {
        "PLACED": "{place} ka aapka order place ho gaya. Lagbhag {left} minute baaki.",
        "ACCEPTED": "{place} ne aapka order accept kar liya. Lagbhag {left} minute baaki.",
        "PREPARING": "{place} mein aapka khana ban raha hai. Lagbhag {left} minute baaki.",
        "OUT_FOR_DELIVERY": "{place} se aapka khana nikal chuka hai. Lagbhag {left} minute baaki.",
        "DELIVERED": "{place} ka aapka order pahunch gaya. Enjoy kijiye!",
        "CANCELLED": "{place} ka aapka order cancel ho gaya.",
    },
    "Hindi in Devanagari script": {
        "PLACED": "{place} से आपका ऑर्डर हो गया। लगभग {left} मिनट बाकी।",
        "ACCEPTED": "{place} ने आपका ऑर्डर स्वीकार कर लिया। लगभग {left} मिनट बाकी।",
        "PREPARING": "{place} में आपका खाना तैयार हो रहा है। लगभग {left} मिनट बाकी।",
        "OUT_FOR_DELIVERY": "{place} से आपका खाना निकल चुका है। लगभग {left} मिनट बाकी।",
        "DELIVERED": "{place} से आपका ऑर्डर पहुँच गया। खाने का आनंद लीजिए!",
        "CANCELLED": "{place} से आपका ऑर्डर रद्द हो गया।",
    },
}


def status_text(order, language):
    return STATUS_WORDS[language][order["status"]].format(place=order["restaurant_name"], left=order["minutes_left"])
