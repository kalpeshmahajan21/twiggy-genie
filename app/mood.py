"""What we answer when the user has a bad mood, is ill, or is in serious distress. Our code writes this, not the model.

We save only the name of a food. The mood, an illness and distress are never saved in the profile."""
import re

from app import chat_store
from app.catalog import add_details, closeness, name_words, read_city, why_removed
from app.db import transaction
from app.errors import ServiceError
from app.hindi_food import plain, to_english
from app.models import SearchFilters
from app.suggestions import find_usual

# ---------- Understanding ----------

VERY = r"(?:(?:so|very|really|quite|too|a|bit|little|just|pretty|feeling) )*"
ANY = r"(?:(?!not |nahi |nahin |नहीं |नही )\S+ ){0,3}"  # up to 3 other words, but no "not"

# Better one care reply too many than one too few. "I'm dying for a biryani" is only hunger, so it is not here.
DISTRESS = [
    r"kill(?:ing)? (?:my|him|her|them)sel(?:f|ves)", r"sui?cid\S*", r"(?:want|wants|wanna|going|wish|ready) (?:to )?die",
    r"feel like dying", r"(?:nobody|no one) would miss me", r"hate my life", r"jump off (?:the|a|my) \S+", r"slit my \S+",
    r"want to disappear", r"(?:cant|cannot) live like this", r"want to end it(?! with)",
    r"wish i (?:was|were) dead", r"end (?:my|his|her) life", r"end it all", r"take my (?:own )?life",
    r"(?:hurt|harm|cut)(?:ting|ing)? myself", r"self harm\S*", r"(?:dont|do not) (?:want to|wanna) (?:live|exist|be alive|be here|wake up)",
    r"(?:no|any) reason to live", r"not worth living", r"better off (?:dead|without me)", r"(?:cant|cannot) go on", r"hopeless",
    r"(?:cant|cannot) take (?:it|this|life) any ?more", r"depress\S*", r"overdose\S*",
    r"kh?ud ?kh?ushi", r"aa?tma ?hatya", r"mar jaa?na (?:chaht\S*|hai)", r"mar(?:na|ne) (?:chaht\S*|hai|ka man+)",
    r"(?:jeena|jina) (?:hi )?nahi\S*", r"nahi\S* jeena", r"jee?ne ka man+ nahi\S*", r"apni jaan (?:de|le)\S*",
    r"jaan de (?:dunga|dungi|doon|du|dena)", r"jaan dene ka man+",
    r"nahi\S* j(?:i|ee) sakt\S*", r"zinda nahi\S* reh\S*", r"sab khatam kar\S*", r"(?:khud|apne aap) ?ko (?:khatam|khatm|nuksaa?n|chot|maar)\S*", r"zindagi kha?ta?m",
    r"zindagi se (?:thak|tang)\S*",
    r"आत्म ?हत्या", r"खुद ?कुशी", r"सुसाइड", r"मर जाना (?:चाह\S*|है)", r"मरना (?:चाह\S*|है)", r"मरने का मन", r"जीना (?:ही )?नहीं",
    r"नहीं जीना", r"जीने का मन नहीं", r"अपनी जान (?:दे|ले)\S*", r"जान दे (?:दूंगा|दूंगी|दूं|देना)",
    r"जान देने का मन", r"नहीं जी सकत\S*", r"जिंदा नहीं रह\S*", r"सब खत्म कर\S*",
    r"खुद को (?:खत्म|नुकसान|चोट|मार)\S*", r"जिंदगी खत्म", r"जिंदगी से (?:थक|तंग)\S*", r"डिप्रे\S*",
]
ILL = [
    r"head ?ache", r"head hurts", r"cough", r"migraine", r"fever", r"unwell", r"nausea", r"vomit\S*", r"flu", r"food poisoning", r"sick(?! of)",
    r"(?:im|am|is|was|feel|feeling|fallen) (?:very )?ill", r"not (?:feeling )?(?:so |very |too )?well(?! done| cooked| made)",
    r"(?:stomach|tummy|body|tooth) ?(?:ache|pain)", r"(?:have|got|caught) a (?:bad )?cold(?! coffee| drink)",
    r"(?:sir|sar|pet|badan) ?(?:me |mein )?dard", r"bukhaa?r", r"tab(?:i|ee)ya?t", r"b(?:i|ee)maa?r", r"khaa?nsi", r"[zj]ukaa?m",
    r"pet kharab", r"ulti",
    r"(?:सिर|सर|पेट|बदन) ?(?:में )?दर्द", r"बुखार", r"तबीयत", r"तबियत", r"बीमार\S*", r"खांसी", r"जुकाम", r"उल्टी", r"पेट खराब",
]
LOW = [
    r"bad mood", r"not (?:in|having) a (?:good|great) (?:mood|day)", r"(?:so|very|really) stressed",
    rf"mood {ANY}(?:off|bad|low|down|sad|spoilt|spoiled|upset|kharab|bura)(?! nahi)",
    r"mood (?:is )?(?:so |very )?(?:not (?:good|great|okay|ok)|(?:bilkul )?(?:bhi )?(?:theek|thik|acch?a|sahi) nahi\S*)",
    r"(?<!not a )(?:bad|rough|terrible|awful|horrible|hard|tough) day", rf"day (?:was|is) {VERY}(?:bad|rough|terrible|awful|horrible|hard)",
    rf"(?:feel|feeling|im|am) {VERY}(?:low|sad|down|upset|lonely|stressed|gloomy|unhappy)(?! for| to)", r"cheer me up",
    rf"(?:man|mann|dil|din) {ANY}(?:udaa?s|kharab|bura)(?! nahi)", r"man+ nahi lag\S*", r"udaa?s", r"dukhi", r"(?:kharab|bura) din",
    rf"मूड {ANY}(?:खराब|ऑफ|बुरा)(?! नहीं)", r"(?:मूड|मन) (?:ठीक|अच्छा|सही) (?:नहीं|नही)", r"उदास", r"दुखी",
    rf"(?:मन|दिन) {ANY}(?:खराब|बुरा)(?! नहीं)", r"मन नहीं लग", r"(?:खराब|बुरा) दिन",
]
LIKE = (r"(?:like|love|prefer|enjoy|pasand|acch?[aie] lagt\S*|achh?[aie] lagt\S*|khaa?t[aie]|पसंद|अच्छ\S* लगत\S*|खात\S*)")
DISLIKE = [rf"(?:dont|do not|never|nahi|nahin|नहीं) {LIKE}", rf"{LIKE} (?:nahi|nahin|नहीं)", "hate"]
WHEN = ["when", "whenever", "if", "jab", "jabhi", "agar", "जब", "अगर"]
ABOUT_AN_ORDER = ["cancel", "refund", "late", "track", "status", "delivery", "cart", "bill", "कैंसल", "बिल"]
NO = {"no", "not", "rehne", "रहने", "nope", "nah", "nahi", "nahin", "mat", "nothing", "नहीं", "नही", "मत"}
NO_AND_POLITE = NO | {
    "thanks", "thank", "you", "good", "need", "mujhe", "now", "hungry", "please", "its", "ok", "okay", "chahiye", "abhi", "kuch", "ji", "do", "bhai",
    "yaar", "bhook", "hai", "i", "am", "im", "dont", "want", "anything", "any", "चाहिए", "अभी", "कुछ", "जी", "मुझे", "दो", "भूख", "है",
}


def words_of(text):
    """Small letters without punctuation, with one way of writing Hindi. "Don't!" becomes "dont"."""
    return " ".join(re.sub(r"[^\w\s\u0900-\u097f]", " ", re.sub(r"['’]", "", plain(text.lower()))).split())


def says(text, patterns):
    """True if one of the patterns is in the text as whole words. \\b does not work with Hindi vowel signs."""
    return re.search(rf"(?<!\S)(?:{plain('|'.join(patterns))})(?!\S)", words_of(text)) is not None


def hears(text):
    """'distress', 'ill', 'low' or None. The most serious one wins."""
    return next((what for what, patterns in (("distress", DISTRESS), ("ill", ILL), ("low", LOW)) if says(text, patterns)), None)


def is_no(text):
    """Only a plain no. "No, show me a dosa" is a new wish."""
    words = set(words_of(text).split())
    return bool(words & {plain(word) for word in NO}) and words <= {plain(word) for word in NO_AND_POLITE}


# ---------- The food the user likes ----------

# Foods that are not in our dataset but that people name. Without a list like this, "I like to sleep" could be saved.
OTHER_FOODS = {
    "ice": "आइस", "cream": "क्रीम", "pizza": "पिज्जा", "momo": "मोमो", "momos": "मोमोज", "maggi": "मैगी", "burger": "बर्गर", "pasta": "पास्ता",
    "sandwich": "सैंडविच", "cake": "केक", "kheer": "खीर", "halwa": "हलवा", "samosa": "समोसा", "jalebi": "जलेबी", "soup": "सूप",
    "chai": "चाय", "tea": "टी", "coffee": "कॉफी", "kulfi": "कुल्फी", "rasgulla": "रसगुल्ला", "pastry": "पेस्ट्री", "poha": "पोहा",
}
NOT_ENOUGH = {"food", "street", "healthy", "north", "south", "indian", "veg", "special", "combo", "bowl"}  # alone they name no dish


def food_in(text):
    """The first food in the text, in small English letters, or None. Only words we know as food are kept."""
    english = {plain(hindi): name for name, hindi in OTHER_FOODS.items()}
    text = " ".join(english.get(plain(word), word) for word in to_english(re.sub("[.!?।]", " ", text)).lower().split())
    with transaction() as conn:
        names = conn.execute("SELECT name FROM dishes UNION SELECT cuisine FROM restaurants").fetchall()
    known = set(OTHER_FOODS).union(*(name_words(row["name"]) for row in names))
    for part in re.split(r",|&|/|(?<!\S)(?:and|or|aur|ya|और|या)(?!\S)", text):
        food = [word for word in re.findall(r"[a-z]+", part) if word in known or word.removesuffix("s") in known]
        if set(food) - NOT_ENOUGH:
            return " ".join(food)
    return None


def food_to_save(text):
    """The food in "when my mood is off, I like brownies", or None. "I would like a brownie" is an order."""
    if hears(text) == "low" and says(text, WHEN) and says(text, [LIKE]) and not says(text, DISLIKE):
        return food_in(text)
    return None


def clean_food(text):
    """For the profile: only the food is kept. An empty text deletes it."""
    if not text or not text.strip():
        return None
    food = food_in(text)
    if food is None:
        raise ServiceError("unknown_food", "I do not know this food. Please write only the name of a dish, such as brownie", 422)
    return food


def save_food(user, food):
    with transaction() as conn:
        conn.execute("UPDATE users SET comfort_food = %s WHERE id = %s", (food, user["id"]))


# ---------- Which dishes we offer ----------

COMFORT_DISHES = ["Chocolate Brownie", "Gulab Jamun", "Pav Bhaji", "Rasmalai", "Fruit Custard", "Masala Dosa", "Millet Khichdi",
                  "Veg Dum Biryani", "Dal Makhani"]  # our own choice from the dataset


def comfort_dishes(user):
    """Up to 2 different dishes: the saved food, then the usual dish, then our comfort dishes. All pass every rule.

    The second value is True if the saved food is not possible. Then the closest dish takes its place."""
    restaurants, dishes = read_city(user)
    possible = []
    for dish in dishes:
        restaurant = restaurants[dish["restaurant_id"]]
        dish = {**add_details(dish, restaurant), "restaurant": restaurant["name"], "cuisine": restaurant["cuisine"]}
        if not why_removed(user, dish, restaurant, SearchFilters(), user["budget"]):
            possible.append(dish)
    possible.sort(key=lambda dish: (-dish["rating"], dish["eta_minutes"], dish["id"]))

    offers, missing = [], False
    if user["comfort_food"]:
        wanted = name_words(user["comfort_food"])
        saved = [dish for dish in possible if wanted <= name_words(dish["name"]) or wanted <= name_words(dish["cuisine"])]
        missing = not saved
        close = [dish for dish in possible if closeness(wanted, dish["name"])]
        close.sort(key=lambda dish: -closeness(wanted, dish["name"]))
        offers += (saved or close)[:1]
    with transaction() as conn:
        usual = find_usual(conn, user)
    if usual and usual["can_order"]:
        offers += [dish for dish in possible if dish["id"] == usual["dish_id"]]
    for name in COMFORT_DISHES:
        offers += [dish for dish in possible if dish["name"].split(" (")[0] == name][:1]

    different = {}
    for dish in offers:
        different.setdefault(dish["name"].split(" (")[0], dish)
    return list(different.values())[:2], missing


# ---------- The answers ----------

# 112 is India's emergency number (mha.gov.in). 14416 is Tele-MANAS, the free helpline of the health ministry (pib.gov.in).
WORDS = {
    "English": {
        "care": "I am really sorry that you are in so much pain. You do not have to go through this alone. Please talk to someone "
                "you trust right now, and stay with them. If you or someone else is in danger, call 112 now, the emergency number "
                "in India. You can also call Tele-MANAS on 14416, day or night. It is free, and trained people will listen.",
        "ill": "I am sorry you are not well. I cannot give medical advice, but I am here whenever you want to order something.",
        "low": "I am sorry you are feeling low.",
        "missing": "I cannot get you {food} right now, so here is the closest dish I found.",
        "missing_all": "I cannot get you {food} right now.",
        "ask": "Would you like one of these? A no is fine too.",
        "nothing": "I found nothing right now that is safe for you, open and in your budget.",
        "stop": "No problem, I will not suggest anything more. Just tell me when you want something.",
        "later": "Just tell me when you want something.",
        "saved": "Saved: {food}. When your mood is off, I will offer it first. You can change or delete it in your profile.",
    },
    "Hinglish": {
        "care": "Mujhe bahut dukh hai ki aap itni takleef mein hain. Aapko yeh akele nahi sehna hai. Please abhi kisi aise insaan se "
                "baat kijiye jis par aapko bharosa hai, aur unke saath rahiye. Agar aap ya koi aur khatre mein hai, to abhi 112 par "
                "call kijiye, yeh India ka emergency number hai. Aap Tele-MANAS ko 14416 par din ya raat kabhi bhi call kar sakte "
                "hain. Yeh free hai, aur wahan trained log aapki baat sunenge.",
        "ill": "Yeh sunkar bura laga ki aap theek nahi hain. Main medical salah nahi de sakti, par jab bhi kuch order karna ho, main yahin hoon.",
        "low": "Yeh sunkar bura laga, main aapke saath hoon.",
        "missing": "{food} abhi nahi mil sakta, isliye yeh sabse milti-julti dish hai.",
        "missing_all": "{food} abhi nahi mil sakta.",
        "ask": "Inmein se kuch chahiye? Nahi bhi theek hai.",
        "nothing": "Abhi aapke liye safe, khula aur budget ke andar kuch nahi mila.",
        "stop": "Koi baat nahi, ab main kuch suggest nahi karungi. Jab kuch chahiye ho, bas bata dijiye.",
        "later": "Jab kuch chahiye ho, bas bata dijiye.",
        "saved": "Save ho gaya: {food}. Jab aapka mood off hoga, main pehle yahi dikhaungi. Aap ise profile mein badal ya delete kar sakte hain.",
    },
    "Hindi in Devanagari script": {
        "care": "मुझे बहुत दुख है कि आप इतनी तकलीफ़ में हैं। आपको यह अकेले नहीं सहना है। कृपया अभी किसी ऐसे इंसान से बात कीजिए जिस पर आपको भरोसा है, "
                "और उनके साथ रहिए। अगर आप या कोई और खतरे में है, तो अभी 112 पर कॉल कीजिए, यह भारत का इमरजेंसी नंबर है। आप Tele-MANAS को "
                "14416 पर दिन या रात कभी भी कॉल कर सकते हैं। यह मुफ़्त है, और वहाँ प्रशिक्षित लोग आपकी बात सुनेंगे।",
        "ill": "यह सुनकर बुरा लगा कि आप ठीक नहीं हैं। मैं मेडिकल सलाह नहीं दे सकती, पर जब भी कुछ ऑर्डर करना हो, मैं यहीं हूँ।",
        "low": "यह सुनकर बुरा लगा, मैं आपके साथ हूँ।",
        "missing": "{food} अभी नहीं मिल सकता, इसलिए यह सबसे मिलती-जुलती डिश है।",
        "missing_all": "{food} अभी नहीं मिल सकता।",
        "ask": "इनमें से कुछ चाहिए? नहीं भी ठीक है।",
        "nothing": "अभी आपके लिए सुरक्षित, खुला और बजट के अंदर कुछ नहीं मिला।",
        "stop": "कोई बात नहीं, अब मैं कुछ नहीं सुझाऊँगी। जब कुछ चाहिए हो, बस बता दीजिए।",
        "later": "जब कुछ चाहिए हो, बस बता दीजिए।",
        "saved": "सेव हो गया: {food}। जब आपका मूड खराब होगा, मैं पहले यही दिखाऊँगी। आप इसे प्रोफ़ाइल में बदल या हटा सकते हैं।",
    },
}

# Our list cannot know every sentence of distress. For the others the model calls this instead of writing something itself.
CARE_TOOL = "show_care_message"
CARE_TOOL_FOR_MODEL = {
    "name": CARE_TOOL,
    "description": "Call this, and write nothing, if the user sounds in serious distress or talks about harming themselves or "
                   "someone else. Our app then shows a safe message. Not for a normal bad mood, an illness or hunger.",
    "parametersJsonSchema": {"type": "object", "properties": {}},
}


def was_said(name, text):
    """True if this earlier text of ours is or ends with our line `name`, in any language."""
    return any(text.endswith(words[name]) for words in WORDS.values())


def reply(user, message, language, budget):
    """Our answer as (text, dishes), or None if the model should answer."""
    words, heard = WORDS[language], hears(message)
    if heard == "distress":
        return words["care"], []
    earlier = chat_store.recent_replies(user["id"])  # the newest first
    if earlier and was_said("ask", earlier[0]) and is_no(message):
        return words["stop"], []
    if heard is None:
        return None
    food = food_to_save(message)
    if food:
        save_food(user, food)
        return words["saved"].format(food=food), []
    if food_in(message) or says(message, ABOUT_AN_ORDER):
        return None  # the user already knows what they want
    if heard == "ill":
        return words["ill"], []
    if any(was_said("stop", text) for text in earlier):
        return f"{words['low']} {words['later']}", []

    dishes, missing = comfort_dishes({**user, "budget": budget or user["budget"]})
    lines = [words["low"]]
    if missing:
        close = dishes and closeness(name_words(user["comfort_food"]), dishes[0]["name"])
        lines.append(words["missing" if close else "missing_all"].format(food=user["comfort_food"]))
    lines += [f"- {dish['name']} from {dish['restaurant']}: Rs {dish['price']}, {dish['eta_minutes']} min" for dish in dishes]
    return "\n".join([*lines, words["ask"] if dishes else words["nothing"]]), dishes


def fact(user, message):
    """One line for the model, if it answers a message with a mood or an illness, or the first one after a care reply."""
    if hears(message) == "ill":
        return ("The user is not well. Start with one short, kind sentence. Give no medical advice, and never say that a food "
                "helps against an illness")
    if hears(message) == "low":
        return "The user feels low. Start with one short, kind sentence. Add only a dish that the user named"
    earlier = chat_store.recent_replies(user["id"])
    if earlier and was_said("care", earlier[0]):
        return "The user was in serious distress a moment ago. Be gentle. Do not suggest food unless the user asks for it now"
    return None
