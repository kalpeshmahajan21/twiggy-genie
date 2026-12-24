"""Chat rules that must not depend on the model: what counts as a yes, and the user's budget."""
import re
import unicodedata

# A message is a yes only if EVERY word is in these lists and at least one part is a real yes.
# Any other word ("but", "coke", "no") means it is not a clear yes, so we ask again.
YES_WORDS = {
    "yes", "yep", "yeah", "yup", "ok", "okay", "sure", "confirm", "confirmed", "proceed", "👍",
    "haan", "haa", "han", "haanji", "hanji", "bilkul", "pakka", "zaroor", "kardo",
    "हाँ", "हां", "बिल्कुल", "पक्का", "ज़रूर", "जरूर",
}
YES_PHRASES = {
    "go ahead", "do it", "place it", "place order", "place the order", "place my order", "order it",
    "kar do", "theek hai", "thik hai", "ठीक है", "कर दो",
}
POLITE_WORDS = {
    "please", "now", "thanks", "thank", "you", "great", "perfect", "good", "fine", "that's", "i", "absolutely",
    "definitely", "ji", "bhai", "yaar", "abhi", "order", "जी", "ऑर्डर", "अभी",
}
ALLOWED_WORDS = YES_WORDS | POLITE_WORDS | {word for phrase in YES_PHRASES for word in phrase.split()}


def is_clear_yes(text):
    if "?" in text:
        return False
    text = unicodedata.normalize("NFC", text.lower())
    words = re.sub(r"[.,!;:।]", " ", text).split()
    if not all(word in {unicodedata.normalize("NFC", w) for w in ALLOWED_WORDS} for word in words):
        return False
    sentence = f" {' '.join(words)} "
    return any(f" {unicodedata.normalize('NFC', yes)} " in sentence for yes in YES_WORDS | YES_PHRASES)


NUMBER = r"(?:₹|rs\.?|inr)?\s*(\d{2,6})\s*(?:₹|rs\b\.?|rupees?|rupaye|rupay|रुपये|रुपए)?"
BUDGET_BEFORE = r"(?:under|below|within|less than|cheaper than|not more than|at most|max|maximum|up ?to|" \
                r"budget(?: is| of| hai| to)?)\s*" + NUMBER
BUDGET_AFTER = NUMBER + r"\s*(?:ke andar|se kam|tak|ka budget|max|budget|के अंदर|से कम|तक|का बजट)"
# "under 30 minutes" is a time, and "under 300 each" is not a total.
NOT_A_TOTAL = r"\s*(?:min|hour|hr|km|मिनट|each|per\b|apiece|/)"


def stated_budget(text):
    """Return the total budget in this message, or None. "under 300" and "300 ke andar" both give 300."""
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower())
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
