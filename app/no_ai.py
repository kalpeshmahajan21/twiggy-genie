"""What the chat can still do when no AI model answers: search, cart, bill and tracking, by simple rules.

The same MCP tools run here, so every safety check stays the same. A clear yes never needs the AI, see agent.py."""
import re

from app.catalog import best_deals_first, cheapest_first, name_words, read_city
from app.chat_rules import bill_text, is_clear_yes, status_text
from app.db import transaction
from app.hindi_food import to_english

TRACK_WORDS = {"track", "where", "status", "kahan", "kidhar", "ट्रैक", "कहाँ", "कहां"}
BILL_WORDS = {"bill", "checkout", "बिल"}
CART_WORDS = {"cart", "कार्ट"}
ASK_HOW_MANY = "It is not clear how many the user wants, so nothing was added. Ask the user how many, and stop"
ONE_DISH = re.compile(r"(?:(?:add|order) )?(?:(\d{1,2}) ?x? )?(.+?) from (.+?)[.!]*", re.IGNORECASE)

WORDS = {
    "English": {
        "no_ai": "The AI is not available right now: every model is busy or has reached its limit. "
                 "Your cart is safe, and I can still search, show your bill, place your order and track it.",
        "too_slow": "This is taking too long, so I stopped waiting for the AI. Your cart is safe, and here is what I can "
                    "do without it.",
        "found": "I found these. To order one, write it like this: {example}",
        "no_match": "No restaurant in {city} has {food}, at any price.",
        "close": "These are close to it, and safe for you. To order one, write it like this: {example}",
        "nothing": "I found nothing that is safe for you, open and in your budget.",
        "help": "Please write a dish name in English letters, such as \"paneer tikka\". You can also write \"bill\", "
                "\"cart\" or \"track\".",
        "not_possible": "I cannot add that dish now. It is closed, not on the menu, or not right for your diet or allergies.",
        "how_many": "How many would you like? Please write it like this: {example}",
        "empty": "Your cart is empty.",
        "cart": "Your cart from {place}:",
        "no_order": "You have no order yet.",
    },
    "Hinglish": {
        "no_ai": "AI abhi available nahi hai: saare models busy hain ya unki limit khatam ho gayi hai. "
                 "Aapka cart safe hai. Main ab bhi search, bill, order aur tracking kar sakti hoon.",
        "too_slow": "AI ko bahut zyada time lag raha hai, isliye maine uska intezaar band kar diya. Aapka cart safe hai. "
                    "AI ke bina main itna kar sakti hoon:",
        "found": "Yeh mila. Order karne ke liye aise likhiye: {example}",
        "no_match": "{city} mein kisi bhi restaurant ke paas {food} nahi hai, kisi bhi daam par.",
        "close": "Yeh usse milte-julte hain aur aapke liye safe hain. Order karne ke liye aise likhiye: {example}",
        "nothing": "Aapke liye safe, khula aur budget ke andar kuch nahi mila.",
        "help": "Dish ka naam English letters mein likhiye, jaise \"paneer tikka\". Aap \"bill\", \"cart\" ya \"track\" "
                "bhi likh sakte hain.",
        "not_possible": "Yeh dish abhi add nahi ho sakti. Restaurant band hai, dish menu mein nahi hai, ya aapki diet ya "
                        "allergy ke liye sahi nahi hai.",
        "how_many": "Kitne chahiye? Aise likhiye: {example}",
        "empty": "Aapka cart khali hai.",
        "cart": "{place} se aapka cart:",
        "no_order": "Aapka abhi koi order nahi hai.",
    },
    "Hindi in Devanagari script": {
        "no_ai": "AI अभी उपलब्ध नहीं है: सभी मॉडल व्यस्त हैं या उनकी सीमा पूरी हो गई है। "
                 "आपका कार्ट सुरक्षित है। मैं अब भी खोज, बिल, ऑर्डर और ट्रैकिंग कर सकती हूँ।",
        "too_slow": "AI को बहुत ज़्यादा समय लग रहा है, इसलिए मैंने उसका इंतज़ार बंद कर दिया। आपका कार्ट सुरक्षित है। "
                    "AI के बिना मैं इतना कर सकती हूँ:",
        "found": "यह मिला। ऑर्डर करने के लिए ऐसे लिखिए: {example}",
        "no_match": "{city} में किसी भी रेस्टोरेंट के पास {food} नहीं है, किसी भी दाम पर।",
        "close": "ये उससे मिलते-जुलते हैं और आपके लिए सुरक्षित हैं। ऑर्डर करने के लिए ऐसे लिखिए: {example}",
        "nothing": "आपके लिए सुरक्षित, खुला और बजट के अंदर कुछ नहीं मिला।",
        "help": "डिश का नाम अंग्रेज़ी अक्षरों में लिखिए, जैसे \"paneer tikka\"। आप \"bill\", \"cart\" या \"track\" भी लिख सकते हैं।",
        "not_possible": "यह डिश अभी नहीं जुड़ सकती। रेस्टोरेंट बंद है, डिश मेन्यू में नहीं है, या आपकी डाइट या एलर्जी के लिए सही नहीं है।",
        "how_many": "कितने चाहिए? ऐसे लिखिए: {example}",
        "empty": "आपका कार्ट खाली है।",
        "cart": "{place} से आपका कार्ट:",
        "no_order": "आपका अभी कोई ऑर्डर नहीं है।",
    },
}


def food_words(message, user):
    """The words of the message that are in any dish name, or a cuisine of this city: "a masala dosa please" -> "masala dosa".

    Dishes of other cities count too, so we can say "no biryani in Pune" instead of not understanding the word."""
    restaurants, _ = read_city(user)
    with transaction() as conn:
        dishes = conn.execute("SELECT DISTINCT name FROM dishes").fetchall()
    known = set().union(*(name_words(dish["name"]) for dish in dishes),
                        *(name_words(place["cuisine"]) for place in restaurants.values()))
    return " ".join(word for word in re.findall(r"[a-z]+", to_english(message).lower()) if word.removesuffix("s") in known)


async def reply(message, food, city, language, suggested, run, cart_changed=False):
    """Returns the text of the answer. run(name, args) calls one MCP tool and returns (ok, result)."""
    words = WORDS[language]
    asked = set(re.findall(r"\w+", message.lower().replace("ँ", "ं"))) | set(message.lower().split())
    one_dish = ONE_DISH.fullmatch(message.strip())

    if cart_changed or is_clear_yes(message) or asked & BILL_WORDS:
        return await show_bill(words, language, run)
    if one_dish:
        quantity, dish, place = one_dish.groups()
        ok, problem = await add_dish(int(quantity or 1), dish, place, run)
        if ok:
            return await show_bill(words, language, run)
        if problem == ASK_HOW_MANY:
            return words["how_many"].format(example=f"2 {dish} from {place}")
        return words["not_possible"]
    if asked & TRACK_WORDS and not food:
        ok, order = await run("track_order", {"order_id": "latest"})
        return status_text(order, language) if ok else words["no_order"]
    if asked & CART_WORDS:
        _, cart = await run("view_cart", {})
        if not cart["items"]:
            return words["empty"]
        lines = [f"{item['quantity']} x {item['name']}: Rs {item['line_total']}" for item in cart["items"]]
        return "\n".join([words["cart"].format(place=cart["restaurant"]["name"]), *lines])
    if food:
        ok, result = await run("search_restaurants", {"query": food})
        dishes = best_deals_first(result, places=3, each=1) if ok else []
        if ok and result["pick"]:  # the dish that is first on the screen is first here too
            dishes = [result["pick"], *(dish for dish in dishes if dish["id"] != result["pick"]["id"])][:3]
        if ok and result["no_match"]:
            sorry = words["no_match"].format(city=city, food=food)
            return "\n".join([sorry, *([list_dishes(result["close_dishes"], words, "close")] if result["close_dishes"] else [])])
        return list_dishes(dishes, words) if dishes else words["nothing"]
    return "\n".join([words["help"], *([list_dishes(suggested, words)] if suggested else [])])


def list_dishes(dishes, words, intro="found"):
    names = [f"{dish['name']} from {dish['restaurant']}" for dish in dishes]
    lines = [f"- {name}: Rs {dish['price']}, {dish['eta_minutes']} min" for name, dish in zip(names, dishes)]
    return "\n".join([words[intro].format(example=names[0]), *lines])


async def show_bill(words, language, run):
    ok, bill = await run("preview_order", {})
    return bill_text(bill, language) if ok else words["empty"]


async def add_dish(quantity, dish_name, restaurant_name, run):
    """Add exactly this dish of exactly this restaurant. The add_to_cart tool checks everything again. Returns (ok, problem)."""
    ok, result = await run("search_restaurants", {"query": restaurant_name})
    places = [place["id"] for place in result["restaurants"] if same(place["name"], restaurant_name)] if ok else []
    if not places:
        return False, None
    ok, menu = await run("get_menu", {"restaurant_id": places[0]})
    dishes = [dish for dish in menu["dishes"] if dish["can_order"] and same(dish["name"], dish_name)] if ok else []
    if not dishes:
        return False, None
    return await run("add_to_cart", {"dish_id": min(dishes, key=cheapest_first)["id"], "quantity": quantity, "mode": "set", "replace_cart": True})


def same(a, b):
    return a.lower().split() == b.lower().split()
