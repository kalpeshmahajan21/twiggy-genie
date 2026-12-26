"""Speech recognition writes "Hey Genie" as "Hey Jenny" or "Hygiene". Our rules read the message without it. web/app/wake.js has the same names."""
import re

HELLO = "hey|hi|hello|he|hay|ok|okay|yo|हे|है|हाय|हेलो|हैलो|ओके|ए"
GENIE = "genie|genies|geni|geenie|jeni|jenie|jeany|jeannie|jeanni|jeanie|jeanne|jenny|jennie|jini|jinni|jinny|ginny|ginni|जिनी|जीनी|जिन्नी|जेनी|जैनी|जीनि|जिनि|जेनि|जैनि|जेन्नी|जेनीं"
AT_THE_START = re.compile(rf"\s*(?:(?:(?:{HELLO})[\s,.!]+)?(?:{GENIE})|hygiene|हाइजीन)[\s,.!?।]+(?=\S)", re.IGNORECASE)


def without_name(text):
    """ "Hey Jenny, 2 dosa" -> "2 dosa". Only at the start, and never the whole message."""
    match = AT_THE_START.match(text)
    return text[match.end():] if match else text
