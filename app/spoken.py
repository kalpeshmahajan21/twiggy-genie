"""How an answer sounds. The browser decides what is said (web/app/spelling.js and voice.js). Here is the same for the first words,
so that our server can start their sound before the browser asks. tests/spoken_examples.json checks both sides."""
import json
import re
import unicodedata
from pathlib import Path

WEB = Path(__file__).parent.parent / "web" / "app"
READY = json.loads((WEB / "ready_sentences.json").read_text("utf8"))  # the browser has these sounds already
SPELLING = json.loads((WEB / "spoken_names.json").read_text("utf8"))


def either(words):
    return "|".join(sorted(words, key=len, reverse=True))


NAMES = {name.lower(): spoken for name, spoken in SPELLING["names"].items()}
NAME = re.compile(rf"(?<![A-Za-z])({either(NAMES)})(?![A-Za-z])", re.IGNORECASE)
SIZE = re.compile(rf"\(({either(SPELLING['sizes'])})\)")
PLACE = re.compile(r"[A-Z][a-z]+ (?:Cafe|Co|Corner|Darbar|Express|House|Hub|Junction|Kitchen|Point) \d+")
FIRST = re.compile(r"([\s\S]{12,}?(?:[.!?।](?=\s)|(?=\n)))\s+[\s\S]+")


def spoken_form(text):
    hindi = bool(re.search(r"[\u0900-\u097f]", text))
    if hindi:
        text = SIZE.sub(lambda size: SPELLING["sizes"][size[1]], NAME.sub(lambda name: NAMES[name[1].lower()], text))
    else:
        text = SIZE.sub(r"\1", re.sub(r"[A-Z][a-z]+", lambda word: SPELLING["words"].get(word[0], word[0]), text))
    text = re.sub(r"(?:Rs\.?|₹)\s*([\d,]*\d)", lambda price: f"{price[1].replace(',', '')} {'रुपये' if hindi else 'rupees'}", text)
    return re.sub(r"[*_#`]", "", re.sub(r"(\d+) x ", r"\1 ", text)).strip()


def first_part(answer):
    """The words of the first sound, or None if we are not sure: only the browser knows which restaurants are on the page."""
    text = spoken_form(answer)
    ready = next((ready for ready in READY.values() if text == ready or text.startswith(ready + " ")), None)
    found = FIRST.fullmatch(text)
    part = ready or (found[1] if found else text)
    unsure = not part or PLACE.search(part) or any(unicodedata.category(letter) == "So" for letter in part)
    return None if unsure else part
