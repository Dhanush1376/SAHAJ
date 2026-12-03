"""Script identification sigma(x) and script-aware normalisation N_sigma (Eq. 1).

Paper (Sec. V-B): "Script is detected from Unicode blocks. N_sigma applies NFC,
unifies nukta and anusvara variants, converts native digits to ASCII so thresholds
match, and standardises the danda, identically for clauses and queries. Romanised
text is passed as is to an encoder trained on transliterated data ... and
transliterated by rule otherwise."

The SAME `normalise()` is called by query understanding, clause indexing,
retrieval and document ingestion. Do not add a second normaliser.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from app.models.schemas import Language, Script

DEVANAGARI = (0x0900, 0x097F)
DEVANAGARI_EXT = (0xA8E0, 0xA8FF)
GURMUKHI = (0x0A00, 0x0A7F)
TELUGU = (0x0C00, 0x0C7F)
MIXED_MIN_SHARE = 0.15  # second script must cover >=15% of letters to count as mixed

ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍﻿"), None)
DEV_DIGITS = {0x0966 + i: str(i) for i in range(10)}
GUR_DIGITS = {0x0A66 + i: str(i) for i in range(10)}
TEL_DIGITS = {0x0C66 + i: str(i) for i in range(10)}
DEV_NUKTA = "़"
GUR_NUKTA = "਼"
DEV_VIRAMA = "्"
DEV_ANUSVARA = "ं"
DEV_CANDRABINDU = "ँ"
GUR_BINDI = "ਂ"
GUR_TIPPI = "ੰ"
DANDA = "।"
DOUBLE_DANDA = "॥"

# homorganic nasal + virama before a consonant -> anusvara (e.g. हिन्दी -> हिंदी)
_DEV_CONS = "क-ह"
_NASAL_CLUSTER = re.compile(f"[ङञणनम]{DEV_VIRAMA}(?=[{_DEV_CONS}])")
_INDIC_PIPE = re.compile(r"(?<=[ऀ-ॿ਀-੿ఀ-౿])\s*\|\s*")
_DIGIT_GROUP_COMMA = re.compile(r"(?<=\d),(?=\d)")
_WS = re.compile(r"\s+")

# Romanised Hindi / Punjabi markers (function words that rarely occur in English).
ROMAN_HI = {"mujhe", "kaise", "kya", "hai", "hain", "sakta", "sakti", "mera", "meri", "mere",
            "kaun", "kitni", "kitna", "chahiye", "milega", "milegi", "liye", "yojana", "sarkari",
            "umar", "umr", "aay", "aamdani", "kisan", "vidhwa", "budhapa", "chhatravriti", "naukri", "ke", "ki"}
ROMAN_PA = {"mainu", "menu", "kiwen", "kive", "sakda", "sakdi", "tuhanu", "hega", "nahi",
            "kehdi", "kehri", "kinni", "milu", "laee", "layi", "yojna", "kisaan", "budhapa", "pinshan", "da", "di"}

# Rule-based transliteration path (paper: "transliterated by rule otherwise").
# A small, auditable lexicon of scheme vocabulary; expansion is appended, never replaces.
ROMAN_LEXICON = {
    "kisan": "किसान ਕਿਸਾਨ", "kisaan": "किसान ਕਿਸਾਨ", "yojana": "योजना ਯੋਜਨਾ", "yojna": "योजना ਯੋਜਨਾ",
    "pension": "पेंशन ਪੈਨਸ਼ਨ", "pinshan": "पेंशन ਪੈਨਸ਼ਨ", "budhapa": "बुढ़ापा वृद्धावस्था ਬੁਢਾਪਾ",
    "chhatravriti": "छात्रवृत्ति ਵਜ਼ੀਫ਼ਾ", "vazifa": "छात्रवृत्ति ਵਜ਼ੀਫ਼ਾ", "vidyarthi": "विद्यार्थी ਵਿਦਿਆਰਥੀ",
    "mahila": "महिला ਔਰਤ", "vidhwa": "विधवा ਵਿਧਵਾ", "aay": "आय ਆਮਦਨ", "aamdani": "आमदनी आय ਆਮਦਨ",
    "umar": "आयु उम्र ਉਮਰ", "umr": "आयु उम्र ਉਮਰ", "sarkari": "सरकारी ਸਰਕਾਰੀ", "beema": "बीमा ਬੀਮਾ",
    "bima": "बीमा ਬੀਮਾ", "dastavez": "दस्तावेज़ ਦਸਤਾਵੇਜ਼", "praman": "प्रमाण पत्र ਸਰਟੀਫਿਕੇਟ",
    "kheti": "खेती ਖੇਤੀ", "majdoor": "मजदूर ਮਜ਼ਦੂਰ", "mazdoor": "मजदूर ਮਜ਼ਦੂਰ", "viklang": "दिव्यांग ਅਪਾਹਜ",
}


@dataclass
class ScriptInfo:
    script: Script
    shares: dict[str, float] = field(default_factory=dict)
    romanised: bool = False
    language: Language = Language.en


def _block(ch: str) -> str | None:
    cp = ord(ch)
    if DEVANAGARI[0] <= cp <= DEVANAGARI[1] or DEVANAGARI_EXT[0] <= cp <= DEVANAGARI_EXT[1]:
        return "Devanagari"
    if GURMUKHI[0] <= cp <= GURMUKHI[1]:
        return "Gurmukhi"
    if TELUGU[0] <= cp <= TELUGU[1]:
        return "Telugu"
    if ch.isascii() and ch.isalpha():
        return "Latin"
    if ch.isalpha() and unicodedata.name(ch, "").startswith("LATIN"):
        return "Latin"
    return None


def identify_script(text: str) -> ScriptInfo:
    """sigma(x): Latin, Devanagari, Gurmukhi, Telugu or Mixed, from Unicode blocks."""
    counts = {"Latin": 0, "Devanagari": 0, "Gurmukhi": 0, "Telugu": 0}
    for ch in text:
        b = _block(ch)
        if b and (ch.isalpha() or unicodedata.category(ch).startswith("M")):
            counts[b] += 1
    total = sum(counts.values())
    if total == 0:
        return ScriptInfo(Script.unknown, {}, False, Language.en)
    shares = {k: v / total for k, v in counts.items()}
    ranked = sorted(shares.items(), key=lambda kv: -kv[1])
    script = Script(ranked[0][0])
    if ranked[1][1] >= MIXED_MIN_SHARE:
        script = Script.mixed

    tokens = set(re.findall(r"[a-z]+", text.lower()))
    hi_hits, pa_hits = len(tokens & ROMAN_HI), len(tokens & ROMAN_PA)
    romanised = shares["Latin"] > 0.5 and (hi_hits + pa_hits) >= 2

    indic = max(("Telugu", "Gurmukhi", "Devanagari"), key=lambda k: shares[k])
    if indic == "Telugu" and shares["Telugu"] >= MIXED_MIN_SHARE:
        lang = Language.te
    elif shares["Gurmukhi"] >= shares["Devanagari"] and shares["Gurmukhi"] >= MIXED_MIN_SHARE:
        lang = Language.pa
    elif shares["Devanagari"] >= MIXED_MIN_SHARE:
        lang = Language.hi
    elif romanised:
        lang = Language.pa if pa_hits > hi_hits else Language.hi
    else:
        lang = Language.en
    return ScriptInfo(script, shares, romanised, lang)


def normalise(text: str, *, strip_nukta: bool = True, lowercase_latin: bool = True) -> str:
    """N_sigma. Deterministic and idempotent: normalise(normalise(x)) == normalise(x)."""
    if not text:
        return ""
    t = unicodedata.normalize("NFC", text)
    t = t.translate(ZERO_WIDTH)
    # NFC decomposes the precomposed nukta letters (U+0958-095F, U+0A59-0A5E are
    # composition exclusions), so stripping the combining nukta unifies variants.
    if strip_nukta:
        t = t.replace(DEV_NUKTA, "").replace(GUR_NUKTA, "")
    # anusvara variants
    t = t.replace(DEV_CANDRABINDU, DEV_ANUSVARA).replace(GUR_TIPPI, GUR_BINDI)
    t = _NASAL_CLUSTER.sub(DEV_ANUSVARA, t)
    # native digits -> ASCII, then drop Indian digit-group commas (2,00,000 -> 200000)
    t = t.translate(DEV_DIGITS).translate(GUR_DIGITS).translate(TEL_DIGITS)
    t = _DIGIT_GROUP_COMMA.sub("", t)
    # danda standardisation
    t = t.replace(DOUBLE_DANDA, DANDA)
    t = _INDIC_PIPE.sub(DANDA + " ", t)
    if lowercase_latin:
        t = "".join(c.lower() if c.isascii() else c for c in t)
    t = _WS.sub(" ", t).strip()
    return unicodedata.normalize("NFC", t)


def romanised_expansion(text: str) -> str:
    """Append native-script equivalents of known romanised scheme terms."""
    extra = [ROMAN_LEXICON[w] for w in re.findall(r"[a-z]+", text.lower()) if w in ROMAN_LEXICON]
    return text if not extra else f"{text} {' '.join(dict.fromkeys(extra))}"


def prepare_query(text: str) -> tuple[str, ScriptInfo]:
    info = identify_script(text)
    q = normalise(text)
    if info.romanised or info.script == Script.mixed:
        q = normalise(romanised_expansion(q))
    return q, info


def approx_tokens(text: str) -> int:
    """|c_i| in Eq. 5: whitespace tokens (configurable, documented approximation)."""
    return max(1, len(text.split()))
