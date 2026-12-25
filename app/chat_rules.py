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
    "hoon", "hun", "chahta", "chahti", "jeena", "raha", "rahi", "aaj", "jab", "bahut", "kharab", "udaas", "dukhi", "mann", "pasand",
}


def reply_language(newest_first):
    """English, Hindi or Hinglish, from the user's messages. A bare "ok" keeps the language used before it."""
    for text in newest_first:
        if re.search("[\u0900-\u097f]", text):
            return "Hindi in Devanagari script"
        if HINGLISH_WORDS & set(re.findall(r"[a-z]+", text.lower())):
            return "Hinglish"
        if not is_clear_yes(text):
            break
    return "English"


# The bill and the final question are written here, not by the model, so a yes always answers the same clear question.
BILL_WORDS = {
    "English": {
        "title": "Your bill from {restaurant}:",
        "total": "Total: Rs {total}. Arrives in about {eta} minutes.",
        "over": "This is Rs {over} over your budget of Rs {budget}.",
        "second": "Orders above Rs 2,000 need a second yes.",
        "question": "Place this order for Rs {total}? (yes/no)",
    },
    "Hinglish": {
        "title": "{restaurant} se aapka bill:",
        "total": "Total: Rs {total}. Lagbhag {eta} minute mein pahunchega.",
        "over": "Yeh aapke Rs {budget} ke budget se Rs {over} zyada hai.",
        "second": "Rs 2,000 se upar ke order ke liye dobara haan chahiye.",
        "question": "Rs {total} ka yeh order place kar doon? (haan/nahi)",
    },
    "Hindi in Devanagari script": {
        "title": "{restaurant} से आपका बिल:",
        "total": "कुल: Rs {total}. लगभग {eta} मिनट में पहुँचेगा।",
        "over": "यह आपके Rs {budget} के बजट से Rs {over} ज़्यादा है।",
        "second": "Rs 2,000 से ऊपर के ऑर्डर के लिए दोबारा हाँ चाहिए।",
        "question": "Rs {total} का यह ऑर्डर कर दूँ? (हाँ/नहीं)",
    },
}


def bill_text(bill, language, second=False):
    """The whole bill in the user's language. The last line is always the yes or no question."""
    words = BILL_WORDS[language]
    total, budget = bill["total"], bill.get("budget")
    lines = [words["title"].format(restaurant=bill["restaurant"]["name"])]
    lines += [f"{item['quantity']} x {item['name']}: Rs {item['line_total']}" for item in bill["items"]]
    lines.append(words["total"].format(total=total, eta=bill["eta_minutes"]))
    if budget and total > budget:
        lines.append(words["over"].format(over=total - budget, budget=budget))
    if second:
        lines.append(words["second"])
    lines.append(words["question"].format(total=total))
    return "\n".join(lines)


PLACED_WORDS = {
    "English": "Your order is placed! Rs {total}, and it arrives in about {eta} minutes. Enjoy your meal!",
    "Hinglish": "Aapka order ho gaya! Rs {total}, lagbhag {eta} minute mein pahunchega. Enjoy kijiye!",
    "Hindi in Devanagari script": "आपका ऑर्डर हो गया! Rs {total}, लगभग {eta} मिनट में पहुँचेगा। खाने का आनंद लीजिए!",
}


def placed_text(order, language):
    return PLACED_WORDS[language].format(total=order["total"], eta=order["eta_minutes"])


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
