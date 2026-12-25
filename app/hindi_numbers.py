"""Turns spoken Hindi numbers into digits: "तीन सौ के अंदर" and "teen sau ke andar" become "300 के अंदर", "300 ke andar"."""
import unicodedata

SMALL = {
    1: "एक ek", 2: "दो do", 3: "तीन teen", 4: "चार char chaar", 5: "पांच पाँच paanch panch", 6: "छह छः छे chhe che",
    7: "सात saat", 8: "आठ aath", 9: "नौ nau", 10: "दस das", 11: "ग्यारह", 12: "बारह", 13: "तेरह", 14: "चौदह", 15: "पंद्रह पन्द्रह",
    16: "सोलह", 17: "सत्रह", 18: "अठारह", 19: "उन्नीस", 20: "बीस bees", 25: "पच्चीस pachees", 30: "तीस tees", 40: "चालीस chalis",
    50: "पचास pachas pachaas", 60: "साठ", 70: "सत्तर sattar", 75: "पचहत्तर", 80: "अस्सी assi", 90: "नब्बे nabbe",
    1.5: "डेढ़ dedh", 2.5: "ढाई dhai",
}
SCALES = {100: "सौ sau", 1000: "हज़ार हजार hazaar hazar hajar"}
PARTS = {0.5: "साढ़े saadhe sadhe", 0.25: "सवा sawa", -0.25: "पौने paune"}  # added to the next number: साढ़े तीन is 3.5


def by_word(table):
    return {unicodedata.normalize("NFC", word): value for value, words in table.items() for word in words.split()}


SMALL, SCALES, PARTS = by_word(SMALL), by_word(SCALES), by_word(PARTS)


def read_number(words):
    """["तीन", "सौ", "पचास"] gives 350. None if the words are not one clear number, such as "दो तीन सौ" (200 or 300)."""
    total, current, part = 0, None, 0
    for word in words:
        if word in PARTS:
            if current is not None or part:
                return None
            part = PARTS[word]
        elif word in SCALES:
            amount = (1 if current is None else current) + part
            if amount >= 100 or (total and SCALES[word] == 1000):
                return None
            if SCALES[word] == 1000:
                total, current = amount * 1000, None
            else:
                current = amount * 100
            part = 0
        else:
            if current is not None and current % 100:
                return None  # a small number right after another small number
            current = (current or 0) + (SMALL[word] if word in SMALL else int(word))
    number = total + (current or 0)
    return int(number) if number == int(number) and not (part and current is None) else None


def number_words_to_digits(text):
    words = unicodedata.normalize("NFC", text).split()
    out, run = [], []
    for i, word in enumerate([*words, ""]):  # the empty word closes a number at the end
        before_scale = word.isdecimal() and i + 1 < len(words) and words[i + 1] in SCALES  # "3 सौ"
        if word in SMALL or word in SCALES or word in PARTS or before_scale:
            run.append(word)
            continue
        if run:
            number = read_number(run)
            out += run if number is None else [str(number)]
            run = []
        out.append(word)
    return " ".join(out).strip()
