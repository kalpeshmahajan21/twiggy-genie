"""Is this a whole sentence that our code answers without the model? Then Genie waits only a short moment after the last word."""
import re

from app import options, thanks
from app.chat_rules import YES_WORDS, accepts_offer, normal
from app.hearing import without_name, without_small_talk
from app.hindi_numbers import SMALL
from app.quantity import only_dish

GOES_ON = set("""and or but with without except in from under below for to the a an some plus also so then because if of like not no x half plate
    और या लेकिन पर के की का को से में साथ बिना अलावा तो कि अगर भी नहीं मगर aur ya lekin par ke ki ka ko se mein me saath bina alawa toh to agar bhi nahi""".split())
UH = set("uh uhh um umm hmm hm er erm उह उम्म अं".split())
ONE_OF_THEM = re.compile(r"(?:the )?(?:first|second|third|last|best|best rated|cheapest)(?: one)?|(?:पहला|पहले|दूसरा|तीसरा|आखिरी|सबसे अच्छा|सबसे सस्ता) ?(?:वाला|वाली)?")


def is_complete(text):
    """Never for a yes: "yes, but ..." must not order anything."""
    message = without_small_talk(without_name(text))
    said = [word for word in re.sub(r"[.,!?;:।]", " ", normal(message)).split()]
    if not said or text.rstrip().endswith((",", "-")) or accepts_offer(text) or set(said) & {normal(word) for word in YES_WORDS}:
        return False
    if ONE_OF_THEM.fullmatch(" ".join(said)):
        return True
    last = re.sub(r"[.,!?;:।]", " ", normal(text)).split()[-1]
    if last in UH | {normal(word) for word in GOES_ON} or last in SMALL or last.isdecimal():
        return False
    return bool(thanks.kind(message) not in (None, "order") or only_dish(message) or options.look(message))

