"""Chat rules that must not depend on the model: what counts as a yes, and the user's budget."""
import re
import unicodedata

from app.hindi_food import to_english, under_in_english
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
    "order place", "kar do", "kar de", "kijiye", "kijie", "kar dijiye", "kar dijie", "mangwa do", "manga do", "theek hai", "thik hai",
    "प्लेस ऑर्डर", "ठीक है", "कर दो", "कर दे", "कर दें", "कीजिए", "कीजिये", "कर दीजिए", "कर दीजिये", "मंगवा दो", "मँगवा दो", "मंगा दो", "मंगवा दीजिए",
]
POLITE_WORDS = {
    "please", "now", "thanks", "thank", "you", "great", "perfect", "good", "fine", "that's", "i", "absolutely",
    "definitely", "ji", "bhai", "yaar", "abhi", "order", "place", "the", "it", "my", "जी", "ऑर्डर", "अभी",
    "प्लीज", "प्लीज़", "प्लेस", "द", "करो", "भाई", "यार", "थैंक्स", "आर्डर", "उसे", "इसे", "डन", "done",
}
THANKS = {"thanks", "thank", "thankyou", "thx", "shukriya", "shukria", "dhanyavad", "dhanyavaad", "dhanyawad", "थैंक्स", "थैंक", "थैंक्यू", "शुक्रिया", "धन्यवाद"}
ONLY_OKAY = {"ok", "okay", "ओके"}  # with a "thank you" this is the end of a talk, not a yes
YES_WITH_ORDER = {"एस"}  # how speech recognition can write "yes". Alone it is only the letter S
ORDER_WORDS = {"order", "ऑर्डर", "आर्डर"}


# "Order pe kar do" is also written as "Order pay कर दो"
ORDER_IT = re.compile(r" (?:order|ऑर्डर|आर्डर) (?:pay|pe|पे) (?:kar do|कर दो) ")
# "theek kar do" alone can mean "correct it", so it is a yes only together with one
YES_AND_FINE = re.compile(r" (?:yes|haan|हाँ|हां) (?:theek|thik|tick|ठीक) (?:kar do|कर दो) ")
AT_ONCE = re.compile(r" (?:right now|right away|immediately) $")  # only at the end: "place the right order" is no yes


def is_clear_yes(text):
    """There is no list of no-words: "nahi", "mat", "but" and every other unknown word already make it unclear."""
    if "?" in text:
        return False
    sentence = f" {' '.join(re.sub(r'[.,!;:।]', ' ', normal(text)).split())} "
    sentence = AT_ONCE.sub(" ", sentence)
    sentence = YES_AND_FINE.sub(" yes ", ORDER_IT.sub(" yes ", sentence))
    for phrase in YES_PHRASES:
        sentence = sentence.replace(f" {normal(phrase)} ", " yes ")
    words = set(sentence.split())
    thanks = bool(words & {normal(word) for word in THANKS})
    yes_words = {normal(word) for word in YES_WORDS}
    if words & {normal(word) for word in ORDER_WORDS}:
        yes_words |= YES_WITH_ORDER
    return bool(words & yes_words - (ONLY_OKAY if thanks else set())) and words <= yes_words | {normal(word) for word in POLITE_WORDS}


ADD_IT = re.compile(r"(?<!\S)(?:add(?: (?:it|that|this|one))?|at it|edit|एडिट|ऐड(?: it)?|एड(?: it)?)(?!\S)")
BEFORE_A_NEW_WISH = re.compile(r"(?<!\S)(?:no|nope|nahi|nahin|नहीं|said|meant)(?!\S)")


def accepts_offer(text):
    """A yes to a dish that Genie offered. It only makes the bill, so here "add it" counts too, which is often heard as "edit" or "at it".

    "No no, I said add it": the words after the no count. For a bill only is_clear_yes counts."""
    words = " ".join(re.sub(r"[.,!;:।]", " ", normal(to_english(text))).split())
    if is_clear_yes(text):
        return True
    if "?" in text or {"not", "don't", "dont", "didn't", "didnt", "never"} & set(words.split()):
        return False
    wish, found = ADD_IT.subn("yes", BEFORE_A_NEW_WISH.split(words)[-1])
    return bool(found) and is_clear_yes(wish)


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


ANY_PRICE = 100_000  # the user took the budget back, so nothing is too expensive

NEGATION = r"(?:not|no|never|without|dont|didnt|doesnt|don't|didn't|doesn't|isn't|needn't|forget|ignore|remove|drop|skip|bina|बिना)"
LINK = r"(?: (?:worry|care|think|follow|keep|look|have|need|want|set|give|say|said|tell|told|telling|saying|ask|asked|mean|you|about|at|for|" \
       r"to|be|of|on|in|a|an|any|my|the|that|this|i|it|is|has|within|under)){0,7} "
HINDI_NOT = r"(?:nahi|nahin|mat|na|नहीं|नही|मत|ना)"
HINDI_LINK = r"(?: (?:\d+|ki|ka|ke|ko|की|का|के|को|hai|है|koi|कोई|chinta|tension|fikar|fikr|चिंता|टेंशन|फिक्र|फ़िक्र|rs|rupees|रुपये))*"
FITS_NOT = re.compile(  # "this is not in my budget" says something about a dish, not about the budget
    r"(?:not|isn't|doesn't) (?:in|within|fit) (?:my |the )?(?:budget|बजट)|"
    r"(?:budget|बजट) (?:me|mein|में|ke andar|के अंदर) (?:nahi|nahin|नहीं)(?! chahiye| चाहिए)")
NO_BUDGET = re.compile("|".join([
    rf"\b{NEGATION}{LINK}(?:budget|बजट)",
    rf"(?:budget|बजट){HINDI_LINK} {HINDI_NOT}(?= *$| (?:karo|kar|lo|hai|chahiye|है|करो|कर|लो|चाहिए))",
    r"(?:budget|बजट)(?: is| does| of \d+)* ?(?:not|n't|doesn't|isn't|no) (?:a |an )?(?:problem|issue|matter|important|fixed|bar)",
    r"(?:budget|बजट) (?:ko )?(?:chhodo|chodo|chhod|hatao|hata|bhool|छोड़ो|छोड़|हटाओ|हटा|भूल)",
    r"(?:नहीं|nahi) (?:कहा|बोला|kaha|bola)[^,.;।]*(?:budget|बजट)",
    rf"(?:andar|tak|kam|अंदर|अन्दर|तक|कम) {HINDI_NOT} (?:chahiye|चाहिए|kaha|bola|कहा|बोला)",
    r"(?:need not|needn't|not have to|doesn't have to|didn't say|never said)(?: it)?(?: be)? (?:under|below|within)",
]))
ANY_PRICE_WORDS = re.compile("|".join([
    r"\bany price\b", r"\bwhatever (?:the |it )?(?:price|costs?)\b", r"\bno (?:price )?limit\b", r"\bno matter (?:the|what) (?:price|cost)",
    r"\b(?:price|cost|money) (?:is |does |do )?(?:not|no|n't|doesn't|isn't|don't) (?:a |an )?(?:problem|issue|matter|bar)",
    r"(?:कितने|कितना) (?:(?:का|की|के) )?भी", r"\bkitne (?:ka|ki|ke) bhi",
    r"(?:jo|जो) (?:bhi|भी) (?:price|budget|daam|keemat|kimat|कीमत|दाम|प्राइस|बजट)",
    r"(?:paise|paiso|paison|पैसे|पैसों) (?:ki|की) (?:chinta|tension|fikar|fikr|चिंता|टेंशन|फिक्र|फ़िक्र)",
]))
NOT_MORE = re.compile(r"(?:zyada|zyaada|jyada|jyaada|upar|ज़्यादा|ज्यादा|ऊपर) (?:nahi|nahin|na|mat|नहीं|नही|न|मत)")


def stated_budget(text):
    """The total budget in this message, ANY_PRICE if the message takes the budget back, or None.

    "under 300", "300 ke andar" and "under 0.3k" all give 300. The newest part of the message wins: "not 250, under 300"."""
    text = re.sub(r"(?<=\d),(?=\d)", "", normal(under_in_english(text)).replace("’", "'"))
    text = re.sub(r"\b(\d{1,2}(?:\.\d+)?) ?k\b", lambda match: str(round(float(match.group(1)) * 1000)), text)
    text = " ".join(number_words_to_digits(text).split())
    budget = None
    for part in re.split(r"[,;!?।]|(?<!rs)\.(?!\d)| but | lekin | लेकिन ", text):
        part = part.strip()
        if NO_BUDGET.search(part) and not FITS_NOT.search(part) and not NOT_MORE.search(part):
            budget = ANY_PRICE
        else:
            budget = number_in_budget(part) or (ANY_PRICE if ANY_PRICE_WORDS.search(part) else budget)
    return budget


def number_in_budget(text):
    for pattern in (BUDGET_BEFORE, BUDGET_AFTER):
        for match in re.finditer(pattern, text):
            if not re.match(NOT_A_TOTAL, text[match.end():]):
                return int(match.group(1))
    return None


def without_budget(text):
    """ "2 masala dosa under 50" becomes "2 masala dosa"."""
    return re.sub(f"{BUDGET_BEFORE}|{BUDGET_AFTER}", " ", normal(under_in_english(text)))


# Common Hindi words in English letters. Words that are also English ("me", "do", "hi", "to") are left out.
HINGLISH_WORDS = {"suno", "arre", "kaisi", "kaise", 
    "hai", "hain", "haan", "haanji", "hanji", "nahi", "nahin", "kya", "kuch", "koi", "mujhe", "mera", "bhai", "yaar",
    "chahiye", "karo", "kardo", "karna", "kar", "ke", "ki", "ka", "ko", "se", "aur", "lekin", "andar", "kam", "tak",
    "khana", "khane", "accha", "acha", "theek", "thik", "tum", "aap", "mein", "wala", "wali", "bilkul", "abhi", "bhi",
    "hoon", "hun", "ek", "kaise", "hua", "paise", "diye", "mangwao", "mangao", "chahta", "chahti", "jeena", "raha", "rahi", "aaj", "jab", "bahut", "kharab", "udaas", "dukhi", "mann", "pasand", "shukriya", "dhanyavad", "dhanyavaad",
}


def only_thanks(text):
    """ "Okay, thank you" is said in every language."""
    return set(re.findall(r"[a-z]+", text.lower())) <= THANKS | ONLY_OKAY | {"you", "bye", "so", "much", "genie"}


def reply_language(newest_first):
    """English, Hindi or Hinglish, from the user's messages. A bare "ok" keeps the language used before it."""
    for text in newest_first:
        if re.search("[\u0900-\u097f]", text):
            return "Hindi in Devanagari script"
        if HINGLISH_WORDS & set(re.findall(r"[a-z]+", text.lower())):
            return "Hinglish"
        if not is_clear_yes(text) and not only_about_payment(text) and not only_thanks(text):
            break
    return "English"


# The final question is written here, not by the model, so a yes always answers the same clear question.
# The screen shows the whole bill. The chat says only the total, which includes everything.
BILL_WORDS = {
    "English": {
        "over": "This is ₹{over:,} over your budget of ₹{budget:,}.",
        "second": "Orders above ₹2,000 need a second yes.",
        "question": "Total ₹{total:,}. Shall I place the order?",
    },
    "Hinglish": {
        "over": "Yeh aapke ₹{budget:,} ke budget se ₹{over:,} zyada hai.",
        "second": "₹2,000 se upar ke order ke liye dobara haan chahiye.",
        "question": "Total ₹{total:,} hai. Order kar doon?",
    },
    "Hindi in Devanagari script": {
        "over": "यह आपके ₹{budget:,} के बजट से ₹{over:,} ज़्यादा है।",
        "second": "₹2,000 से ऊपर के ऑर्डर के लिए दोबारा हाँ चाहिए।",
        "question": "Total ₹{total:,} है। Order कर दूँ?",
    },
}


# The wallet holds demo money only. Every line says so.
WALLET_WORDS = {
    "English": {
        "low": 'Your demo wallet has only Rs {balance:,} of demo money, which is not enough. Say "cash on delivery" (simulated)',
        "fill": ', or "add demo money" to fill it up to Rs {limit:,}.',
        "too_big": ". Your demo wallet limit is Rs {limit:,}. You can raise it in your profile.",
        "filled": "Your demo wallet now has Rs {balance:,} of demo money.",
        "noted": "Okay, I will use that for your next order. What would you like to eat?",
    },
    "Hinglish": {
        "low": 'Aapke demo wallet mein sirf Rs {balance:,} demo money hai, yeh kam hai. Kahiye "cash on delivery" (simulated)',
        "fill": ', ya "demo money add karo", taaki wallet Rs {limit:,} tak bhar jaye.',
        "too_big": ". Demo wallet ki limit Rs {limit:,} hai. Aap ise profile mein badha sakte hain.",
        "filled": "Aapke demo wallet mein ab Rs {balance:,} demo money hai.",
        "noted": "Theek hai, agle order ke liye yahi rakhungi. Aap kya khana chahenge?",
    },
    "Hindi in Devanagari script": {
        "low": 'आपके डेमो वॉलेट में सिर्फ़ Rs {balance:,} डेमो मनी है, यह कम है। कहिए "कैश ऑन डिलीवरी" (सिर्फ़ डेमो)',
        "fill": ', या "डेमो मनी जोड़ो", ताकि वॉलेट Rs {limit:,} तक भर जाए।',
        "too_big": "। डेमो वॉलेट की लिमिट Rs {limit:,} है। आप इसे प्रोफ़ाइल में बढ़ा सकते हैं।",
        "filled": "आपके डेमो वॉलेट में अब Rs {balance:,} डेमो मनी है।",
        "noted": "ठीक है, अगले ऑर्डर के लिए यही रखूँगी। आप क्या खाना चाहेंगे?",
    },
}


def low_wallet_line(wallet, language):
    """The demo wallet has too little. Filling it up only helps if the limit is high enough for this bill."""
    words = WALLET_WORDS[language]
    way_out = "fill" if wallet["limit"] >= wallet["total"] else "too_big"
    return (words["low"] + words[way_out]).format(balance=wallet["balance"], limit=wallet["limit"])


def bill_text(bill, language, second=False):
    """What the chat says about a bill, in the user's language. The last line is the yes or no question.

    Only if the demo wallet has too little, it ends with the two ways out. Then a yes does not order anything."""
    words = BILL_WORDS[language]
    total, budget = bill["total"], bill.get("budget")
    lines = []
    if budget and total > budget:
        lines.append(words["over"].format(over=total - budget, budget=budget))
    wallet = bill.get("wallet")
    if wallet and not wallet["enough"]:
        return "\n".join([*lines, low_wallet_line({**wallet, "total": total}, language)])
    if second:
        lines.append(words["second"])
    lines.append(words["question"].format(total=total))
    return "\n".join(lines)


PLACED_WORDS = {
    "English": "Your order is placed! It arrives in about {eta} minutes.",
    "Hinglish": "Aapka order ho gaya! Lagbhag {eta} minute mein pahunchega.",
    "Hindi in Devanagari script": "Order हो गया! लगभग {eta} मिनट में पहुँचेगा।",
}


PAID_WORDS = {
    "English": {
        "back": "Your order is cancelled. Rs {total:,} of demo money is back in your demo wallet. You now have Rs {left:,}.",
    },
    "Hinglish": {
        "back": "Aapka order cancel ho gaya. Rs {total:,} demo money aapke demo wallet mein wapas aa gaye. Ab Rs {left:,} hain.",
    },
    "Hindi in Devanagari script": {
        "back": "आपका ऑर्डर कैंसल हो गया। Rs {total:,} डेमो मनी आपके डेमो वॉलेट में वापस आ गई। अब Rs {left:,} हैं।",
    },
}


def placed_text(order, language):
    return PLACED_WORDS[language].format(eta=order["eta_minutes"])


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
    return "wallet" if words & WALLET and (words & PAY or only_payment_words(words)) else None  # "Demo wallet" is what the button says


def only_about_payment(text):
    """True if our code can answer this message alone. "Cash, and make it two" also changes the cart, so the model gets it."""
    return payment_wish(text) is not None and only_payment_words(payment_words(text))


AGAIN = {"English": "Sorry, please say that again.", "Hinglish": "Phir se boliye, please.", "Hindi in Devanagari script": "फिर से बोलिए।"}


def asks_again(language):
    return AGAIN[language]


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


# The bill on the screen shows delivery and tax. The chat speaks about them only if the user asks.
CHARGES = (r"(?:delivery (?:fees?|charges?|costs?|(?:is |ki |bhi )*free)|free delivery|\btax(?:es)?\b|\bgst\b|"
           r"(?:डिलीवरी|डिलिवरी) (?:फीस|फ़ीस|चार्ज|शुल्क|(?:है )?फ्री)|टैक्स|जीएसटी)")
CHARGES_SENTENCE = re.compile(rf"(?:[^.!?।\n]|\.(?=\d))*{CHARGES}(?:[^.!?।\n]|\.(?=\d))*[.!?।]?", re.IGNORECASE)


def asks_about_charges(text):
    return bool(re.search(CHARGES + r"|is (?:the )?delivery free", text, re.IGNORECASE))


def remove_charges(text):
    """Drop every sentence about the delivery fee or tax."""
    return CHARGES_SENTENCE.sub("", text)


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


# ---------- One language in an answer ----------

DEVANAGARI = re.compile("[\u0900-\u097f]")
SENTENCE = re.compile(r"(?:[^.!?।\n]|\.(?=\d))+[.!?।\s]*|[.!?।\s]+")
ENGLISH_WORDS = {"the", "is", "are", "i", "you", "your", "would", "it", "and", "for", "from", "of", "have", "found", "this", "that", "with", "can", "will"}
OTHER_SCRIPT = ("For now I understand English, Hindi and Hinglish. Please say it in one of them.\n"
                "अभी मैं English, Hindi और Hinglish समझती हूँ। कृपया इनमें से किसी एक में बोलिए।")


def is_other_script(text):
    """True for Tamil, Telugu, Kannada and every other script that is not English or Hindi."""
    return any(letter.isalpha() and not unicodedata.name(letter, "").startswith(("LATIN", "DEVANAGARI")) for letter in text)


def is_in_language(sentence, language):
    """Dish and restaurant names are English in every language, so only other words count."""
    words = re.findall(r"[a-z]+", sentence.lower())
    hindi, hinglish = bool(DEVANAGARI.search(sentence)), len((HINGLISH_WORDS | {"aapko", "aapka", "aapki", "yeh", "doon"}) & set(words)) > 1
    if language == "English":
        return not hindi and not hinglish
    if language == "Hinglish" and hindi:
        return False
    return hindi or hinglish or len(ENGLISH_WORDS & set(words)) < 2


def in_one_language(text, language):
    """The model sometimes mixes two languages. Sentences that are not in the user's language are taken out."""
    return "".join(sentence for sentence in SENTENCE.findall(text) if is_in_language(sentence, language))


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
