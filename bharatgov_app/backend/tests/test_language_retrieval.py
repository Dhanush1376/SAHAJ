"""Script identification, N_sigma, query understanding and Algorithm 1 selection."""
import pytest

from app.core.normalise import identify_script, normalise, prepare_query
from app.core.query_understanding import extract_income, understand
from app.core.retrieval import select_evidence
from app.db.vector import build_filter


@pytest.mark.parametrize("text,script,lang", [
    ("Which schemes can I get?", "Latin", "en"), ("मुझे कौन सी योजना मिलेगी?", "Devanagari", "hi"),
    ("ਮੈਨੂੰ ਕਿਹੜੀ ਯੋਜਨਾ ਮਿਲੇਗੀ?", "Gurmukhi", "pa"), ("pension योजना for मेरी माँ", "Mixed", "hi"),
    ("", "Unknown", "en"),
])
def test_identify_script(text, script, lang):
    i = identify_script(text)
    assert i.script.value == script and i.language.value == lang


def test_romanised_detection():
    hi = identify_script("mujhe kisan yojana kaise milegi")
    pa = identify_script("mainu pension kiwen milu, tuhanu pata hai")
    assert hi.romanised and hi.language.value == "hi"
    assert pa.romanised and pa.language.value == "pa"
    assert not identify_script("I am a farmer looking for support").romanised


def test_nfc_nukta_anusvara_digits_danda():
    assert normalise("ज़मीन") == normalise("जमीन")                          # nukta (precomposed vs plain)
    assert normalise("ज़") == normalise("ज")                       # U+095B ज़ composition exclusion
    assert normalise("हिन्दी") == normalise("हिंदी")                          # homorganic nasal -> anusvara
    assert normalise("हँसी") == normalise("हंसी")                            # candrabindu -> anusvara
    assert normalise("ਸੰਤ") == normalise("ਸੰਤ".replace("ਂ", "ੰ"))  # tippi -> bindi
    assert normalise("आय २,००,००० है") == "आय 200000 है"                    # Devanagari digits + Indian grouping
    assert normalise("ਆਮਦਨ ੧੮੦੦੦੦") == "ਆਮਦਨ 180000"                        # Gurmukhi digits
    assert normalise("वाक्य॥ अगला") == normalise("वाक्य। अगला") == normalise("वाक्य | अगला")
    assert normalise("A‍B  C") == "ab c"                               # ZWJ removed, whitespace, lowercase


def test_normalisation_idempotent():
    for t in ["हिन्दी ज़मीन २०२५", "ਪੈਨਸ਼ਨ ੧੨", "Rs. 2,50,000 Income"]:
        assert normalise(normalise(t)) == normalise(t)


def test_romanised_expansion_appends_native_terms():
    q, info = prepare_query("kisan yojana kaise milegi mujhe")
    assert "किसान" in q and "kisan" in q and info.romanised


@pytest.mark.parametrize("text,value", [
    ("my annual income is 2.5 lakh", 250000), ("income Rs 180000", 180000), ("आय 2 लाख है", 200000),
    ("ਆਮਦਨ 1.8 ਲੱਖ", 180000), ("I earn 15 thousand per month", 180000), ("मेरी मासिक आय 10 हजार", 120000),
    ("I am 45 years old", None),
])
def test_income_units(text, value):
    from app.core.normalise import normalise as n
    assert extract_income(n(text)) == value


@pytest.mark.parametrize("text,attrs,intent", [
    ("I am a 67 year old farmer in Punjab, income 1.5 lakh", {"age": 67, "occupation": "farmer", "state": "Punjab", "annual_income": 150000}, "find_schemes"),
    ("मैं 65 साल का किसान हूँ, पंजाब में रहता हूँ। क्या मैं पात्र हूँ?", {"age": 65, "occupation": "farmer", "state": "Punjab"}, "check_eligibility"),
    ("ਮੇਰੀ ਉਮਰ 70 ਸਾਲ ਹੈ ਅਤੇ ਮੈਨੂੰ ਕੋਈ ਪੈਨਸ਼ਨ ਨਹੀਂ ਮਿਲਦੀ", {"age": 70}, "find_schemes"),
    ("What documents do I need for the pension?", {}, "list_documents"),
    ("I am a widow, no pension", {"gender": "female", "marital_status": "widowed", "receives_govt_pension": False}, "find_schemes"),
    ("compare the two scholarship schemes", {}, "compare_schemes"),
])
def test_understanding(text, attrs, intent):
    u = understand(text)
    got = {k: v["value"] for k, v in u.attributes.items()}
    for k, v in attrs.items():
        assert got.get(k) == v, (k, got)
    assert u.intent == intent


def test_sensitive_attributes_never_inferred():
    u = understand("I am a farmer from Punjab looking for help")
    assert not {"category", "disability", "gender", "marital_status"} & set(u.attributes)


# ---- Algorithm 1 evidence selection --------------------------------------------------
def H(cid, sid, sim, text=None, tokens=10, group=None):
    return ({"clause_id": cid, "scheme_id": sid, "text": text or f"text {cid}", "token_count": tokens,
             "parallel_group": group, "language": "en", "kind": "general"}, sim)


def test_select_sorts_dedups_caps_and_budgets():
    hits = [H("a1", "A", 0.7), H("a2", "A", 0.9), H("a3", "A", 0.8), H("a4", "A", 0.75),
            H("b1", "B", 0.85, text="text a2"),        # duplicate text of a2 (normalised_text absent -> text)
            H("c1", "C", 0.6, group="g"), H("c1hi", "C", 0.65, group="g"),  # parallel translations
            H("d1", "D", 0.5, tokens=1000)]
    ev, cands = select_evidence(hits, m=2, budget=60)
    ids = [e.clause_id for e in ev]
    assert ids[:2] == ["a2", "a3"]                       # sorted by similarity, cap m=2 for scheme A
    assert "a1" not in ids and "a4" not in ids
    assert "b1" not in ids                               # duplicate text dropped
    assert "c1hi" in ids and "c1" not in ids             # keep the higher-similarity translation
    assert "d1" not in ids                               # would exceed budget B -> stop
    assert sum(e.tokens for e in ev) <= 60
    assert cands == list(dict.fromkeys(e.scheme_id for e in ev))  # candidates come only from E


def test_budget_break_is_greedy_stop():
    ev, _ = select_evidence([H("x", "X", 0.9, tokens=50), H("y", "Y", 0.8, tokens=20), H("z", "Z", 0.7, tokens=5)], m=3, budget=60)
    assert [e.clause_id for e in ev] == ["x"]  # Algorithm 1 line 9: break, not continue


def test_filter_builder_uses_atlas_supported_operators():
    f = build_filter({"state": "Punjab", "level": "state", "scheme_ids": ["A"]})
    assert f == {"$and": [{"status": {"$eq": "active"}}, {"state": {"$in": ["Punjab", "ALL"]}}, {"level": {"$eq": "state"}},
                          {"scheme_id": {"$in": ["A"]}}]}


def test_retrieval_respects_state_filter(client):
    r = client.post("/api/retrieval", json={"query": "pension", "filters": {"state": "Haryana"}}).json()
    from app.db.store import get_db
    states = {s["scheme_id"]: s["states"] for s in get_db().schemes.find({}, {"scheme_id": 1, "states": 1})}
    assert r["candidates"] and all("Haryana" in states[c] or "ALL" in states[c] for c in r["candidates"])
    assert r["index"].startswith("dev-exact-cosine")


@pytest.mark.models
def test_multilingual_parallel_queries_retrieve_same_scheme():
    from app.core.retrieval import retrieve
    tops = [retrieve(q).candidates[0] for q in ("old age pension in Punjab", "पंजाब में वृद्धावस्था पेंशन",
                                                 "ਪੰਜਾਬ ਵਿੱਚ ਬੁਢਾਪਾ ਪੈਨਸ਼ਨ", "punjab mein budhapa pension")]
    assert len(set(tops)) == 1 and tops[0] == "DEMO-PB-OAP-01"


def test_parallel_group_prefers_answer_language_and_keeps_own_similarity():
    hits = [({"clause_id": "x-en", "scheme_id": "X", "text": "pension amount", "token_count": 5, "parallel_group": "g", "language": "en"}, 0.80),
            ({"clause_id": "x-pa", "scheme_id": "X", "text": "ਪੈਨਸ਼ਨ ਰਕਮ", "token_count": 5, "parallel_group": "g", "language": "pa"}, 0.74),
            ({"clause_id": "y-en", "scheme_id": "Y", "text": "other", "token_count": 5, "parallel_group": "h", "language": "en"}, 0.77)]
    ev, _ = select_evidence(hits, m=3, budget=100, prefer_language="pa")
    assert [e.clause_id for e in ev] == ["x-pa", "y-en"]      # group g ordered by its best sim (0.80) before h (0.77)
    assert ev[0].similarity == 0.74                           # reports its own cosine, not the group's
    ev2, _ = select_evidence(hits, m=3, budget=100)           # no preference: plain Algorithm 1
    assert [e.clause_id for e in ev2] == ["x-en", "y-en"]


# ---- Telugu ---------------------------------------------------------------------------
def test_telugu_script_language_and_digits():
    from app.core.normalise import identify_script, normalise
    info = identify_script("నాకు పెన్షన్ కావాలి")
    assert info.script.value == "Telugu" and info.language.value == "te"
    assert normalise("వయస్సు ౬౭") == "వయస్సు 67"
    assert normalise(normalise("పంజాబ్‌లో ౨,౦౦,౦౦౦")) == normalise("పంజాబ్‌లో ౨,౦౦,౦౦౦")  # idempotent


def test_telugu_query_understanding():
    from app.core.query_understanding import understand
    u = understand("నా వయస్సు 67 సంవత్సరాలు, నేను పంజాబ్‌లో నివసిస్తున్నాను. నా ఆదాయం 1.5 లక్షలు, పెన్షన్ రావడం లేదు")
    a = {k: v["value"] for k, v in u.attributes.items()}
    assert u.language == "te"
    assert a == {"age": 67, "state": "Punjab", "annual_income": 150000.0, "receives_govt_pension": False}
    assert understand("నేను రైతును, నాకు 2 ఎకరాల భూమి ఉంది").attributes["land_holding_acres"]["value"] == 2.0


def test_telugu_seed_is_parallel_and_rules_unchanged():
    from app.seed.synthetic_schemes import build
    schemes, clauses, rules = build()
    te = [c for c in clauses if c["language"] == "te"]
    en = [c for c in clauses if c["language"] == "en"]
    assert len(te) == len(en) and {c["parallel_group"] for c in te} == {c["parallel_group"] for c in en}
    assert all("te" in s["name"] and "te" in s["languages"] for s in schemes)
    assert all(r["clause_id"].endswith("-en") and "te" in r["description"] for r in rules)
    # every ₹ figure in a Telugu clause matches its English clause
    import re
    by_group = {c["parallel_group"]: c for c in en}
    for c in te:
        money = r"₹\d[\d,]*\d"  # stop before a sentence comma after the amount
        assert re.findall(money, c["text"]) == re.findall(money, by_group[c["parallel_group"]]["text"]), c["clause_id"]


@pytest.mark.parametrize("text,age", [
    ("I am 67 and live in Punjab. Is there a pension?", 67), ("I'm 45, a farmer in Punjab", 45),
    ("I am 5 members family in Punjab", None), ("I am 30 lakh in debt", None),
])
def test_bare_i_am_number_is_age_only_at_clause_end(text, age):
    got = understand(text).attributes.get("age")
    assert (got["value"] if got else None) == age
