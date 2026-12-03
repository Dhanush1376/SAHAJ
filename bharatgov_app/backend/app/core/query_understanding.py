"""Query understanding (Sec. V-A): intent tagging and typed attribute extraction.

The paper says "an LLM tags the intent ... and extracts attributes". Default here is
a deterministic multilingual pattern extractor (auditable, offline). When an LLM
provider is configured, `llm_extract` may add attributes, but every value is
validated against the typed schema and given a lower confidence (below gamma), so
LLM-extracted facts are shown for confirmation and never decide eligibility alone.

Units are normalised (e.g. "2.5 lakh" -> 250000 INR). Attributes not mentioned stay
undefined. Patterns run on N_sigma-normalised text (nukta stripped, ASCII digits).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.attributes import STATES, coerce
from app.core.normalise import identify_script, normalise

# Confidence for values matched by an explicit pattern in the citizen's own words.
# Documented choice: >= default gamma (0.85) so a clearly stated fact is usable, while
# the UI shows it as "detected from your question" and lets the citizen correct it.
PATTERN_CONFIDENCE = 0.9
LLM_CONFIDENCE = 0.6

INTENTS = ["find_schemes", "check_eligibility", "explain_criteria", "list_documents", "compare_schemes",
           "understand_benefit", "follow_up", "check_document"]

_INTENT_PATTERNS: list[tuple[str, str]] = [
    ("check_document", r"\b(check|verify|upload)\b.*\b(certificate|document)|प्रमाणपत्र.*(जांच|जाँच|अपलोड)|ਸਰਟੀਫਿਕੇਟ.*(ਜਾਂਚ|ਅਪਲੋਡ)|(సర్టిఫికేట్|ధృవీకరణ పత్రం).*(తనిఖీ|అప్లోడ్)"),
    ("compare_schemes", r"\b(compare|comparison|difference|versus|vs)\b|तुलना|अंतर|फर्क|ਤੁਲਨਾ|ਫਰਕ|పోలిక|తేడా"),
    ("list_documents", r"\b(documents?|papers?|certificates?|dastavez|kagaj|kagzat)\b|दस्तावेज|कागजात|कागज|ਦਸਤਾਵੇਜ|ਕਾਗਜ|పత్రాలు|డాక్యుమెంట్"),
    ("check_eligibility", r"\b(eligib\w*|qualify|can i (get|apply|avail)|am i)\b|पात्र|योग्य|मिल सकत|ਯੋਗ|ਮਿਲ ਸਕਦ|patra|milega|milegi|milu|అర్హత|అర్హుల"),
    ("explain_criteria", r"\b(criteria|conditions?|rules?|requirements?)\b|शर्त|मानदंड|ਸਰਤ|ਮਾਪਦੰਡ|షరతు|నిబంధన"),
    ("understand_benefit", r"\b(benefits?|how much|amount)\b|लाभ|कितना पैसा|राशि|ਲਾਭ|ਕਿੰਨਾ|ਰਕਮ|ప్రయోజనం|ఎంత డబ్బు|మొత్తం"),
]
_FOLLOW_UP = r"^\s*(and|what about|also|it|this|that)\b|इस योजना|उस योजना|ਇਸ ਯੋਜਨਾ|ਉਸ ਯੋਜਨਾ|^(और|ਅਤੇ)\b"

_STATE_ALIASES: dict[str, str] = {s.lower(): s for s in STATES}
_STATE_ALIASES.update({
    "पंजाब": "Punjab", "ਪੰਜਾਬ": "Punjab", "हरियाणा": "Haryana", "ਹਰਿਆਣਾ": "Haryana", "दिल्ली": "Delhi",
    "ਦਿੱਲੀ": "Delhi", "राजस्थान": "Rajasthan", "ਰਾਜਸਥਾਨ": "Rajasthan", "उत्तर प्रदेश": "Uttar Pradesh",
    "बिहार": "Bihar", "हिमाचल प्रदेश": "Himachal Pradesh", "ਹਿਮਾਚਲ": "Himachal Pradesh", "चंडीगढ": "Chandigarh",
    "ਚੰਡੀਗੜ": "Chandigarh", "महाराष्ट्र": "Maharashtra", "मध्य प्रदेश": "Madhya Pradesh", "गुजरात": "Gujarat",
    "up": "Uttar Pradesh", "mp": "Madhya Pradesh", "j&k": "Jammu and Kashmir",
    "పంజాబ్": "Punjab", "హర్యానా": "Haryana", "ఢిల్లీ": "Delhi", "రాజస్థాన్": "Rajasthan",
    "ఉత్తర ప్రదేశ్": "Uttar Pradesh", "బీహార్": "Bihar", "తెలంగాణ": "Telangana", "ఆంధ్ర ప్రదేశ్": "Andhra Pradesh",
    "ఆంధ్రప్రదేశ్": "Andhra Pradesh", "కర్ణాటక": "Karnataka", "తమిళనాడు": "Tamil Nadu", "మహారాష్ట్ర": "Maharashtra",
    "ఒడిశా": "Odisha", "కేరళ": "Kerala",
})

_OCCUPATION = [
    ("farmer", r"\b(farmer|farming|cultivator|kisan|kisaan|kheti)\b|किसान|खेती|कृषक|ਕਿਸਾਨ|ਖੇਤੀ|రైతు|వ్యవసాయ"),
    ("student", r"\b(student|studying|vidyarthi|college|school)\b|छात्र|छात्रा|विद्यार्थी|ਵਿਦਿਆਰਥੀ|ਪੜ੍ਹਦ|ਪੜ੍ਹ ਰਿਹਾ|ਪੜ੍ਹ ਰਹੀ|విద్యార్థి|చదువుతున్న"),
    ("labourer", r"\b(labou?rer|worker|majdoor|mazdoor|daily wage)\b|मजदूर|श्रमिक|ਮਜਦੂਰ|ਕਾਮਾ|కూలీ|కార్మిక"),
    ("artisan", r"\b(artisan|weaver|potter|carpenter|craftsman)\b|कारीगर|बुनकर|ਕਾਰੀਗਰ|చేనేత|కళాకార"),
    ("unemployed", r"\b(unemployed|jobless|berozgar)\b|बेरोजगार|ਬੇਰੁਜ਼ਗਾਰ|ਬੇਰੁਜਗਾਰ|నిరుద్యోగ"),
    ("homemaker", r"\b(homemaker|housewife|grihini)\b|गृहिणी|ਘਰੇਲੂ ਔਰਤ|గృహిణి"),
    ("salaried", r"\b(salaried|employee|job in|government job|private job)\b|नौकरी करता|ਨੌਕਰੀ ਕਰਦ|ఉద్యోగం చేస్తు"),
]
_GENDER = [
    ("female", r"\b(woman|women|female|girl|lady|mahila|widow|mother|daughter)\b|महिला|स्त्री|लडकी|विधवा|ਔਰਤ|ਕੁੜੀ|ਵਿਧਵਾ|ਮਹਿਲਾ|మహిళ|స్త్రీ|అమ్మాయి|వితంతు"),
    ("male", r"\b(man|male|boy|gentleman|purush)\b|पुरुष|लडका|ਆਦਮੀ|ਮੁੰਡਾ|ਪੁਰਸ|పురుషుడు|అబ్బాయి"),
]
_CATEGORY = [("sc", r"\b(sc|scheduled caste)\b|अनुसूचित जाति|ਅਨੁਸੂਚਿਤ ਜਾਤੀ|ఎస్సీ|షెడ్యూల్డ్ కుల"),
             ("st", r"\b(st|scheduled tribe)\b|अनुसूचित जनजाति|ਅਨੁਸੂਚਿਤ ਕਬੀਲ|ఎస్టీ|షెడ్యూల్డ్ తెగ"),
             ("obc", r"\bobc\b|अन्य पिछडा|ओबीसी|ਓਬੀਸੀ|ਪਛੜੀ ਸ੍ਰੇਣੀ|ఓబీసీ|వెనుకబడిన తరగత"),
             ("ews", r"\bews\b|आर्थिक रूप से कमजोर|ईडब्ल्यूएस|ఈడబ్ల్యూఎస్"),
             ("general", r"\b(general category)\b|सामान्य वर्ग|ਜਨਰਲ ਵਰਗ|జనరల్ వర్గ")]

_NUM = r"(\d+(?:\.\d+)?)"
_AGE = [rf"\b(?:age|aged|umar|umr)\s*(?:is|of|:)?\s*{_NUM}", rf"{_NUM}\s*(?:years?|yrs?|year-old|saal|sal|varsh)\b",
        rf"{_NUM}\s*(?:वर्ष|साल|ਸਾਲ)", rf"(?:आयु|उम्र|ਉਮਰ)\s*(?:है|:)?\s*{_NUM}", rf"{_NUM}\s*(?:की उम्र|ਦੀ ਉਮਰ)",
        rf"{_NUM}\s*(?:సంవత్సర|ఏళ్ల|ఏళ్ళ|ఏండ్ల)", rf"(?:వయస్సు|వయసు)\D{{0,8}}?{_NUM}",
        # "I am 67 and live in Punjab": a bare number straight after "I am" is an age only when the
        # clause ends there (punctuation, "and" or end of text), so "I am 5 members" is not read as age.
        rf"\b(?:i am|i'm|im)\s+(\d{{1,3}})(?=\s*(?:[,.!?;]|and\b|&|$))"]
_INCOME_CTX = r"(?:income|earn\w*|salary|aay|aamdani|kamai|आय|आमदनी|कमाई|ਆਮਦਨ|ਕਮਾਈ|ఆదాయ|సంపాదన|₹|rs\.?|inr|rupees?|रुपये|रुपए|ਰੁਪਏ|రూపాయ)"
_LAKH = r"(?:lakh|lac|lakhs|लाख|ਲੱਖ|ਲਖ|లక్ష)"
_THOUSAND = r"(?:thousand|hazar|hajar|k\b|हजार|ਹਜਾਰ|వేల|వేలు)"
_MONTHLY = r"(?:per month|a month|monthly|mahina|mahine|महीना|महीने|मासिक|ਮਹੀਨਾ|ਮਹੀਨੇ|నెలకు|నెలవారీ)"


@dataclass
class QueryUnderstanding:
    text: str
    normalised: str
    language: str
    script: str
    romanised: bool
    intent: str
    attributes: dict[str, dict[str, Any]] = field(default_factory=dict)
    state: str | None = None
    scheme_mentions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _first(patterns: list[str], text: str) -> re.Match | None:
    for p in patterns:
        m = re.search(p, text, flags=re.IGNORECASE)
        if m:
            return m
    return None


def extract_income(t: str) -> float | None:
    if not re.search(_INCOME_CTX, t, re.IGNORECASE):
        return None
    monthly = bool(re.search(_MONTHLY, t, re.IGNORECASE))
    m = re.search(rf"{_NUM}\s*{_LAKH}", t, re.IGNORECASE)
    if m:
        v = float(m.group(1)) * 100000
    elif (m := re.search(rf"{_NUM}\s*{_THOUSAND}", t, re.IGNORECASE)):
        v = float(m.group(1)) * 1000
    elif (m := re.search(rf"(?:{_INCOME_CTX})\D{{0,25}}?(\d{{4,9}})|(\d{{4,9}})\s*(?:{_INCOME_CTX})", t, re.IGNORECASE)):
        v = float(m.group(1) or m.group(2))
    else:
        return None
    return v * 12 if monthly else v


def understand(text: str, known_scheme_names: dict[str, str] | None = None) -> QueryUnderstanding:
    info = identify_script(text)
    t = normalise(text)
    intent = "find_schemes"
    for name, pat in _INTENT_PATTERNS:
        if re.search(pat, t, re.IGNORECASE):
            intent = name
            break
    if intent == "find_schemes" and re.search(_FOLLOW_UP, t, re.IGNORECASE) and len(t.split()) <= 8:
        intent = "follow_up"

    attrs: dict[str, dict[str, Any]] = {}

    def put(name: str, value: Any, conf: float = PATTERN_CONFIDENCE) -> None:
        try:
            attrs[name] = {"value": coerce(name, value), "confidence": conf, "source": "query_extraction"}
        except ValueError:
            pass

    if (m := _first(_AGE, t)):
        put("age", m.group(1))
    if (inc := extract_income(t)) is not None:
        put("annual_income", inc)
    for alias, canon in sorted(_STATE_ALIASES.items(), key=lambda kv: -len(kv[0])):
        a = normalise(alias)
        # Telugu attaches case endings to the noun (పంజాబ్‌లో = "in Punjab"), so only the left edge is checked there.
        right = "" if re.search(r"[ఀ-౿]", a) else r"(?![\wऀ-੿ఀ-౿])"
        if re.search(rf"(?<![\wऀ-੿ఀ-౿]){re.escape(a)}{right}", t, re.IGNORECASE):
            put("state", canon)
            break
    for occ, pat in _OCCUPATION:
        if re.search(pat, t, re.IGNORECASE):
            put("occupation", occ)
            if occ == "student":
                put("is_student", True)
            break
    for g, pat in _GENDER:
        if re.search(pat, t, re.IGNORECASE):
            put("gender", g)
            break
    if re.search(r"\b(widow|widowed|vidhwa)\b|विधवा|ਵਿਧਵਾ|వితంతు", t, re.IGNORECASE):
        put("marital_status", "widowed")
    for c, pat in _CATEGORY:  # sensitive: only when explicitly stated
        if re.search(pat, t, re.IGNORECASE):
            put("category", c)
            break
    if re.search(r"\b(disabled|disability|divyang|handicapped|viklang)\b|दिव्यांग|विकलांग|ਅਪਾਹਜ|ਦਿਵਿਆਂਗ|ਅਪੰਗ|వికలాంగ|దివ్యాంగ|వైకల్య", t, re.IGNORECASE):
        put("disability", True)
    if re.search(r"\b(no|not|don'?t|do not|never)\b[^.]{0,25}\bpension|pension\b[^.]{0,15}\b(nahi|nahin)\b|पेंशन\s*नहीं|ਪੈਨਸਨ\s*ਨਹੀਂ|(?:పెన్షన్|పింఛను|పింఛన్)[^.]{0,20}(?:లేదు|రావడం లేదు|రాదు)", t, re.IGNORECASE):
        put("receives_govt_pension", False)
    elif re.search(r"\b(i (get|receive)|getting|receiving)\b[^.]{0,20}pension|पेंशन मिलती है|ਪੈਨਸਨ ਮਿਲਦੀ ਹੈ|(?:పెన్షన్|పింఛను|పింఛన్) (?:వస్తోంది|వస్తుంది|పొందుతున్నా)", t, re.IGNORECASE):
        put("receives_govt_pension", True)
    if (m := re.search(rf"{_NUM}\s*(?:acres?|ekad|एकड|ਏਕੜ|ਏਕੜ|ఎకరా|ఎకరం)", t, re.IGNORECASE)):
        put("land_holding_acres", m.group(1))

    mentions = []
    for sid, name in (known_scheme_names or {}).items():
        n = normalise(name)
        if n and len(n) > 3 and n in t:
            mentions.append(sid)

    return QueryUnderstanding(text=text, normalised=t, language=info.language.value, script=info.script.value,
                              romanised=info.romanised, intent=intent, attributes=attrs,
                              state=attrs.get("state", {}).get("value"), scheme_mentions=mentions)
