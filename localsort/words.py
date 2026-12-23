"""Search in Hindi and Gujarati, on this computer.

The picture model reads English. Words you type in Hindi or Gujarati, in their own
letters or (the common ones) in English letters, are looked up in a list that is
part of LocalSort (data/words.txt), so nothing is sent to a translation service.
Names of people and places are recognised by how they sound: "આશા" finds Asha.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).parent / "data" / "words.txt"
LONGEST = 4  # words in one entry
ALIKE = 0.8  # how closely a name must sound like the one you typed

_GUJARATI = re.compile("[\u0a80-\u0aff]")
_INDIC = re.compile("[\u0900-\u097f\u0a80-\u0aff]")
_WORD = re.compile("(?:[\\w\u200c\u200d]|[\u0900-\u0963\u0966-\u097f\u0a80-\u0aff])+")
# Endings Gujarati writes onto the word: in, of, from, to, with..., and plurals.
_GU_ENDINGS = ("વાળાં", "વાળા", "વાળી", "વાળો", "વાળું", "માંથી", "માં", "નાં", "ના", "ની", "નો", "નું",
               "થી", "ને", "ઓ")
_HI_ENDINGS = ("वाला", "वाली", "वाले", "ियों", "ियां", "ियाँ", "ओं", "ों", "ें", "एं")
# Words that say nothing about what's in the photo.
_FILLER = set("""का की के को में से पर और या है हैं वाला वाली वाले साथ मेरा मेरी मेरे हमारा हमारी हमारे ने यह वह एक पास ऊपर नीचे सामने
हुआ हुई हुए रहा रही रहे था थे थी जो कुछ कई सारे बहुत भी दृश्य करीबी मौजूद पृष्ठभूमि रंग रंगों जहां वहां जिसमें जिसके जिसपर दिख दिखता
करते कर अंदर बाहर पीछे आगे ओर तरफ लिए लगे लगा लगी रखे रखा रखी बने बना बनी भरे भरा पहने समय प्रकार वस्तु वस्तुएं चीज़ चीज़ें तरह दे गया गए
फोटो तस्वीर तस्वीरें चित्र तसवीर फ़ोटो दिखाओ दिखाएं ढूंढो
છું હતા હતી હતો જે કેટલાક ઘણા બધા પણ દૃશ્ય દ્રશ્ય રંગ રંગના રંગની રંગનો રંગનું જ્યાં ત્યાં જેમાં અંદર બહાર પાછળ આગળ તરફ માટે વચ્ચે
રહેલા રહેલી પહેરેલા પહેરેલી વસ્તુ વસ્તુઓ જેવું જેવા થયેલ કરતા કરતી કરતો લીધેલા પાડેલા
ના ની નો નું નાં ને માં થી પર અને કે છે સાથે મારા મારી મારો મારું અમારા અમારી અમારું આ તે એક પાસે ઉપર નીચે સામે વાળા વાળી વાળો
ફોટો ફોટા ફોટાઓ તસવીર તસ્વીર તસવીરો બતાવો શોધો""".split())


def _norm(text: str) -> str:
    """One way of writing it: without the dots and marks people often leave out."""
    text = unicodedata.normalize("NFD", text.lower())
    text = re.sub("[\u200c\u200d\u093c\u0abc]", "", text)          # joiners, the dot below (nukta)
    text = text.replace("\u0901", "\u0902").replace("\u0a81", "\u0a82")  # chandrabindu as anusvara
    # A nasal before a consonant is written both ways: हिन्दी, हिंदी.
    text = re.sub("[\u0919\u091e\u0923\u0928\u092e]\u094d(?=[\u0915-\u0939])", "\u0902", text)
    text = re.sub("[\u0a99\u0a9e\u0aa3\u0aa8\u0aae]\u0acd(?=[\u0a95-\u0ab9])", "\u0a82", text)
    # Long and short i and u are mixed up all the time.
    return text.translate({0x0940: 0x093F, 0x0942: 0x0941, 0x0908: 0x0907, 0x090A: 0x0909,
                           0x0AC0: 0x0ABF, 0x0AC2: 0x0AC1, 0x0A88: 0x0A87, 0x0A8A: 0x0A89})


@lru_cache(maxsize=1)
def _words() -> dict[tuple[str, ...], str]:
    """{(words as typed, one way): English}; the first entry in the file wins."""
    out: dict[tuple[str, ...], str] = {}
    for line in FILE.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        english, *forms = line.split("|")
        for form in ",".join(forms).split(","):
            key = tuple(_norm(form).split())
            if key:
                out.setdefault(key, english)
    return out


_ENDS = re.compile("(?:[\u093e-\u094d\u0902\u0903\u0abe-\u0acd\u0a82\u0a83\u092f\u0aaf]|[\u0913\u0a93])+$")


@lru_cache(maxsize=1)
def _stems() -> dict[str, str]:
    """{a word without its last vowel: English}, for the many forms a word takes
    (पेड़, पेड़ों, पेड़ो). Not when two different words would become the same."""
    out: dict[str, str | None] = {}
    for key, english_word in _words().items():
        if len(key) == 1 and has_indic(key[0]):
            stem = _ENDS.sub("", key[0])
            if len(stem) >= 2:
                out[stem] = english_word if out.get(stem, english_word) == english_word else None
    return {k: v for k, v in out.items() if v}


def _by_stem(word: str) -> str | None:
    if not has_indic(word):
        return None
    for b in _bare(word):
        stem = _ENDS.sub("", b)
        if len(stem) >= 2 and stem != word and stem in _stems():
            return _stems()[stem]
    return None


def has_indic(text: str) -> bool:
    return bool(_INDIC.search(text))


def _bare(word: str) -> list[str]:
    """The word, then the word without an ending."""
    out = [word]
    for ending in (_GU_ENDINGS if _GUJARATI.search(word) else _HI_ENDINGS):
        e = _norm(ending)
        if word.endswith(e) and len(word) - len(e) >= 2:
            out.append(word[:-len(e)])
    return out


# --- names, by sound ----------------------------------------------------------
_CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलळवशषसह",
                       "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l l v sh sh s h".split()))
_VOWELS = dict(zip("अआइईउऊऋएऐओऔऍऑ", "a a i i u u ri e ai o au e o".split()))
_SIGNS = dict(zip("ािीुूृेैोौॅॉ", "a i i u u ri e ai o au e o".split()))


def sound(text: str) -> str:
    """Roughly how a word sounds, in English letters: गोवा -> gova, Shreya -> sreya."""
    out = []
    # Gujarati letters stand in the same order as the Hindi ones, 0x180 further on.
    s = "".join(chr(ord(c) - 0x180) if _GUJARATI.match(c) else c for c in unicodedata.normalize("NFD", text.lower()))
    s = re.sub("[\u093c\u200c\u200d]", "", s)
    for i, c in enumerate(s):
        nxt = s[i + 1:i + 2]
        if c in _CONSONANTS:
            out.append(_CONSONANTS[c])
            if nxt and nxt not in _SIGNS and nxt != "\u094d":
                out.append("a")  # the vowel that isn't written; silent at the end
        elif c in _VOWELS:
            out.append(_VOWELS[c])
        elif c in _SIGNS:
            out.append(_SIGNS[c])
        elif c in "ंँ":
            out.append("n")
        elif c.isalnum() and c.isascii():
            out.append(c)
    r = "".join(out)
    for a, b in (("chh", "ch"), ("ph", "f"), ("sh", "s"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("kh", "k"),
                 ("gh", "g"), ("jh", "j"), ("w", "v"), ("ee", "i"), ("oo", "u"), ("z", "j"), ("y", "i"), ("q", "k")):
        r = r.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", r)


def _named(word: str, names: list[str], least: float) -> str | None:
    """The name (or a word of it) that sounds like `word`."""
    best, found = least, None
    mine = sound(word)
    if len(mine) < 3:
        return None
    for name in names:
        for part in {name, name.split()[0]}:
            theirs = sound(part)
            if len(theirs) >= 3 and theirs[0] == mine[0]:
                like = SequenceMatcher(None, mine, theirs).ratio()
                if like > best or (like == best and found is None):
                    best, found = like, part
    return found


# --- a whole search --------------------------------------------------------------
def english(query: str, names: list[str] = ()) -> tuple[str, list[str]]:
    """(the search in English, words that aren't in the list).

    `names`: people and places this library knows. A search that is already in
    English comes back as it was."""
    known = _words()
    raw = _WORD.findall(query)
    norm = [_norm(w) for w in raw]
    filler = {_norm(w) for w in _FILLER}
    out, unknown, changed, i = [], [], False, 0
    while i < len(raw):
        hit = None
        for n in range(min(LONGEST, len(raw) - i), 0, -1):
            *first, last = norm[i:i + n]
            hit = next((known[k] for k in ((*first, b) for b in _bare(last)) if k in known), None)
            if hit:
                break
        indic = has_indic(raw[i])
        if norm[i] == _norm("बीच") and i and norm[i - 1] == _norm("के"):
            hit, n = None, 1  # "के बीच" is between, not a beach
        elif not hit and norm[i] not in filler:
            hit, n = _by_stem(norm[i]), 1
        if indic and names and (n == 1 or not hit):
            # Pooja is a prayer and a friend: exactly your friend's name wins.
            for b in dict.fromkeys(_bare(raw[i])):
                name = _named(b, names, 0.999 if hit else ALIKE)
                if name:
                    hit, n = name, 1
                    break
        if hit:
            out.append(hit)
            changed = True
            i += n
            continue
        if indic and (norm[i] in filler or norm[i] == _norm("बीच")):
            changed = True
        elif indic and raw[i].isdigit():
            out.append("".join(str(unicodedata.digit(c)) for c in raw[i]))
            changed = True
        elif indic:
            unknown.append(raw[i])  # the picture model can't read it: leave it out
        else:
            out.append(raw[i])
        i += 1
    return (" ".join(out) if changed and out else query), unknown
