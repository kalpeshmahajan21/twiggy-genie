"""Turns food words in Hindi letters into the English letters of our dataset: "मसाला डोसा" becomes "masala dosa".

Speech recognition writes Hindi words in Hindi letters. The model should translate them, but it does not always."""
import re
import unicodedata

# Every word of our dish, restaurant and cuisine names, with the ways it is written in Hindi.
FOOD = {
    "aloo": "आलू", "bhaji": "भाजी", "bhature": "भटूरे भटूरा", "bhel": "भेल", "biryani": "बिरयानी बिरियानी", "bowl": "बाउल बोल",
    "brownie": "ब्राउनी", "butter": "बटर", "cafe": "कैफे", "chaat": "चाट", "chettinad": "चेट्टीनाड चेटीनाड", "chicken": "चिकन",
    "chikki": "चिक्की", "chilli": "चिली चिल्ली", "chinese": "चाइनीज चाइनीस", "chocolate": "चॉकलेट चाकलेट", "chole": "छोले",
    "coastal": "कोस्टल", "combo": "कॉम्बो", "corner": "कॉर्नर", "crab": "क्रैब", "curry": "करी", "custard": "कस्टर्ड",
    "dabeli": "दाबेली", "dal": "दाल", "darbar": "दरबार", "desi": "देसी", "desserts": "डेजर्ट डिजर्ट डेजर्ट्स", "dosa": "डोसा दोसा",
    "dragon": "ड्रैगन", "dum": "दम", "egg": "एग अंडा अंडे अंडों", "express": "एक्सप्रेस", "fish": "फिश मछली", "food": "फूड", "fried": "फ्राइड",
    "fruit": "फ्रूट", "fry": "फ्राई", "green": "ग्रीन", "grill": "ग्रिल", "grilled": "ग्रिल्ड", "gulab": "गुलाब", "hakka": "हक्का",
    "healthy": "हेल्दी", "house": "हाउस", "hub": "हब", "hyderabadi": "हैदराबादी", "idli": "इडली", "indian": "इंडियन",
    "jamun": "जामुन", "jeera": "जीरा", "josh": "जोश", "junction": "जंक्शन", "kadai": "कढ़ाई कड़ाही कड़ाई", "kathi": "काठी",
    "khichdi": "खिचड़ी", "kitchen": "किचन", "kung": "कुंग", "large": "लार्ज", "lemon": "लेमन", "makhani": "मखनी",
    "manchurian": "मंचूरियन मन्चूरियन", "masala": "मसाला", "medu": "मेदु मेडू", "millet": "मिलेट", "mutton": "मटन",
    "mysore": "मैसूर", "noodles": "नूडल्स", "north": "नॉर्थ", "paneer": "पनीर", "pani": "पानी", "pao": "पाओ", "paratha": "पराठा परांठा",
    "pav": "पाव", "peanut": "पीनट", "point": "पॉइंट", "prawn": "प्रॉन झींगा", "puri": "पूरी", "quinoa": "किनोआ क्विनोआ",
    "rasmalai": "रसमलाई", "rava": "रवा", "regular": "रेगुलर", "rice": "राइस", "rogan": "रोगन", "roll": "रोल", "royal": "रॉयल",
    "salad": "सलाद", "sambar": "सांभर सांबर", "schezwan": "शेजवान सेजवान", "seafood": "सीफूड", "south": "साउथ", "special": "स्पेशल",
    "spice": "स्पाइस", "sprouts": "स्प्राउट्स", "street": "स्ट्रीट", "sweet": "स्वीट", "tadka": "तड़का", "thali": "थाली",
    "tiffin": "टिफिन", "tikka": "टिक्का", "upma": "उपमा", "urban": "अर्बन", "vada": "वड़ा वडा", "veg": "वेज",
}


# English words that change an order. The browser's speech recognition writes them in Hindi letters.
CHANGES = {"make": "मेक", "it": "इट आईटी", "no": "नो", "three": "थ्री", "four": "फोर", "five": "फाइव", "more": "मोर",
           "cheap": "चीप", "cheaper": "चीपर", "cheapest": "चीपेस्ट",
           "hey": "हे", "can": "कैन", "you": "यू", "i": "आई", "want": "वांट वॉन्ट", "for": "फॉर", "me": "मी", "the": "द", "so": "सो", "actually": "एक्चुअली",
           "order": "ऑर्डर आर्डर", "under": "अंडर", "best": "बेस्ट", "rated": "रेटेड", "fastest": "फास्टेस्ट", "first": "फर्स्ट", "second": "सेकंड सेकेंड",
           "third": "थर्ड", "one": "वन", "choose": "चूज"}


# How people and speech recognition also write our food words in English letters
SPELLINGS = {"tika": "tikka", "biriyani": "biryani", "briyani": "biryani", "biriani": "biryani", "dossa": "dosa", "idly": "idli",
             "panneer": "paneer", "panir": "paneer", "jamoon": "jamun", "samber": "sambar", "manchuria": "manchurian"}


def plain(word):
    """Without the dot below a letter and with one kind of nasal sign, because people write both in different ways."""
    return unicodedata.normalize("NFD", word).replace("\u093c", "").replace("ँ", "ं")


ENGLISH = {plain(word): english for english, words in (FOOD | CHANGES).items() for word in words.split()}


def under_in_english(text):
    """ "यू दो अंदर 250" is how a browser can hear "you do under 250". In Hindi the number comes first: "250 के अंदर"."""
    return re.sub(r"(यू (?:दो|डू) )?(?:अंदर|अंडर) (?=₹?\d)", lambda match: ("you do " if match[1] else "") + "under ", text)


def to_english(text):
    """Change the food words we know and keep everything else."""
    text = under_in_english(text)
    # Without the signs । and ॥ (0964 and 0965), which end a sentence
    text = re.sub(r"[\u0900-\u0963\u0966-\u097f]+", lambda word: ENGLISH.get(plain(word[0]), word[0]), text)
    text = re.sub(r"\bfood custard\b", "fruit custard", text, flags=re.IGNORECASE)
    text = re.sub(r"[A-Za-z]+", lambda word: SPELLINGS.get(word[0].lower(), word[0]), text)
    return text.replace("make ए ", "make it ")  # these two are how "fruit custard" and "make it" can be heard
