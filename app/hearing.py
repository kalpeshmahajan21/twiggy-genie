"""Speech recognition writes "Hey Genie" as "Hey Jenny" or "Hygiene". Our rules read the message without it. web/app/wake.js has the same names."""
import re

from app.chat_rules import normal
from app.hindi_numbers import SMALL

HELLO = "hey|hi|hello|he|hay|ok|okay|yo|look|listen|namaste|suno|arre|are|अरे|सुनो|नमस्ते|हे|है|हाय|हेलो|हैलो|ओके|ए"
GENIE = "genie|genies|geni|geenie|jeni|jenie|jeany|jeannie|jeanni|jeanie|jeanne|jenny|jennie|jini|jinni|jinny|ginny|ginni|जिनी|जीनी|जिन्नी|जेनी|जैनी|जीनि|जिनि|जेनि|जैनि|जेन्नी|जेनीं"
HELLOS = "hey|hi|hii|hello|hay|हाय|हेलो|हैलो|namaste|namaskar|नमस्ते|नमस्कार".split("|")
AT_THE_START = re.compile(rf"\s*(?:(?:(?:{HELLO})[\s,.!]+)?(?:{GENIE})|hygiene|हाइजीन)[\s,.!?।]+(?=\S)", re.IGNORECASE)


FILLER = "u+h+|u+m+|h+m+|er|erm|अं|उम्म|उह"
SMALL_TALK = [(re.compile(rf"(?<!\S)(?:{pattern})(?!\S)[\s,]*", re.IGNORECASE), instead) for pattern, instead in [
    (rf"(?:{FILLER})[,.]*", ""),
    (r"^(?:(?:okay|ok|ओके|अच्छा|accha|acha|ठीक है|theek hai),? )?(?:so|toh|तो|सो),?", ""),
    (r"(?:to )?(?:एक|ek) (?:काम|kaam) (?:करो|कीजिए|karo|kijiye),?", ""),
    (r"i think,?|(?:will|would) be (?:great|good|nice|perfect|fine)[.!]*", ""),
    (r"(?:उसकी|इसकी|uski|iski) (?:जगह|jagah),?|instead of (?:that|this|it),", "instead "),
]]
TWICE = re.compile(r"(?<!\S)([^\W\d]\S*)(?:[\s,]+\1(?!\S))+", re.IGNORECASE)


ONLY_WITH_HER_NAME = "ok|okay|yo|look|listen|suno|arre|are|अरे|सुनो|ओके|ए|हे".split("|")  # alone they are no greeting
HINDI_CALL = {"suno", "arre", "सुनो", "अरे"}  # these tell the language. "हे जिनी" does not: it is how "Hey Genie" can be written
THERE = {"are", "you", "there"}


def words_of(text):
    return set(re.sub(r"[.,!?;:।]", " ", normal(text)).split())


def only_hello(text):
    """True for "Hey Genie", "Hi there", "Genie?", "Suno Genie" and "Genie, are you there?"."""
    said, hellos, names = words_of(text), {normal(word) for word in HELLOS}, {normal(word) for word in GENIE.split("|")}
    if said & names:
        hellos |= {normal(word) for word in ONLY_WITH_HER_NAME} | THERE
    return said == THERE or bool(said) and (said <= names or bool(said & hellos) and said <= hellos | names | {"there", "ji", "जी"})


def with_one_name(text):
    """ "thank you, Jini" -> "thank you, genie", so a thanks keeps the language that was used before it."""
    return re.sub(rf"(?<!\S)(?:{GENIE})(?=$|[\s,.!?।])", "genie", text, flags=re.IGNORECASE)


def without_small_talk(text):
    """ "Actually I I want uh something sweet" -> "Actually I want something sweet". "do do dosa" stays: do is also the number two."""
    plain = TWICE.sub(lambda match: match[0] if match[1].lower() in SMALL else match[1], text)
    for pattern, instead in SMALL_TALK:
        plain = pattern.sub(instead, plain)
    return plain.strip() or text


def without_name(text):
    """ "Hey Jenny, 2 dosa" -> "2 dosa". Only at the start, and never the whole message."""
    match = AT_THE_START.match(text)
    return text[match.end():] if match else text
