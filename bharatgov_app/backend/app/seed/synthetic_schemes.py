"""SYNTHETIC demonstration corpus.

Synthetic demonstration data — not an official government scheme.
Every record below is invented for development and testing. Names carry a "Demo"
prefix, sources use the `synthetic://` scheme (never a government domain) and the
UI shows the synthetic label wherever a scheme appears. Real schemes must be added
through the ingestion pipeline from official sources, with rules left in
`proposed` status until an expert approves them.

Rules here are pre-marked `approved` by the "synthetic-seed" reviewer so the demo
works end-to-end; that approval is itself labelled synthetic.
"""
from __future__ import annotations

from app.models.schemas import SYNTHETIC_LABEL

SRC = "synthetic://bharatgov-demo/guidelines/{sid}"
SRC_TITLE = "Synthetic demonstration guideline ({sid}) — not an official document"


def _clauses(sid: str, state: list[str], level: str, category: str, items: list[tuple[str, str, dict[str, str]]]):
    out = []
    for idx, (kind, section, texts) in enumerate(items, 1):
        for lang, text in texts.items():
            out.append({"clause_id": f"{sid}-C{idx}-{lang}", "scheme_id": sid, "text": text, "language": lang,
                        "kind": kind, "source_title": SRC_TITLE.format(sid=sid), "source_url": SRC.format(sid=sid),
                        "source_section": section, "source_published": "2026-01-15", "source_version": 1,
                        "parallel_group": f"{sid}-C{idx}", "state": state, "level": level, "category": category,
                        "status": "active"})
    return out


def _rule(sid, rid, attr, op, val, group, clause_idx, desc, document_field=False, epsilon=None):
    return {"rule_id": f"{sid}-{rid}", "scheme_id": sid, "attribute": attr, "operator": op, "value": val,
            "group_id": f"{sid}-{group}", "clause_id": f"{sid}-C{clause_idx}-en", "source_url": SRC.format(sid=sid),
            "version": 1, "status": "approved", "description": desc, "document_field": document_field,
            "epsilon": epsilon, "proposed_by": "synthetic-seed", "reviewed_by": "synthetic-seed (demo approval)"}


def _doc(doc_type, en, hi, pa, certifies=(), mandatory=True, clause=None):
    return {"doc_type": doc_type, "name": {"en": en, "hi": hi, "pa": pa}, "mandatory": mandatory,
            "certifies": list(certifies), "clause_id": clause}


AADHAAR_NOTE = {"en": "Identity is verified by the department at application time; this service does not collect identity numbers.",
                "hi": "पहचान का सत्यापन विभाग आवेदन के समय करता है; यह सेवा पहचान संख्या एकत्र नहीं करती।",
                "pa": "ਪਛਾਣ ਦੀ ਤਸਦੀਕ ਵਿਭਾਗ ਅਰਜ਼ੀ ਸਮੇਂ ਕਰਦਾ ਹੈ; ਇਹ ਸੇਵਾ ਪਛਾਣ ਨੰਬਰ ਇਕੱਠੇ ਨਹੀਂ ਕਰਦੀ।"}


def build() -> tuple[list[dict], list[dict], list[dict]]:
    schemes, clauses, rules = [], [], []

    def add(scheme: dict, cl: list[dict], rl: list[dict]):
        scheme.update(synthetic=True, synthetic_label=SYNTHETIC_LABEL, official_source_url=SRC.format(sid=scheme["scheme_id"]),
                      source_published="2026-01-15", languages=["en", "hi", "pa"], version=1, status="active",
                      source_documents=[{"title": SRC_TITLE.format(sid=scheme["scheme_id"]),
                                         "url": SRC.format(sid=scheme["scheme_id"]), "version": 1}],
                      notes=AADHAAR_NOTE, application_url=None)
        schemes.append(scheme)
        clauses.extend(cl)
        rules.extend(rl)

    # ---------------------------------------------------------------- DS1 farmer income support
    sid = "DEMO-FARM-01"
    add({"scheme_id": sid, "name": {"en": "Demo Smallholder Farmer Income Support", "hi": "डेमो लघु किसान आय सहायता",
                                    "pa": "ਡੈਮੋ ਛੋਟੇ ਕਿਸਾਨ ਆਮਦਨ ਸਹਾਇਤਾ"},
         "description": {"en": "Synthetic central scheme giving yearly income support to small farmers.",
                         "hi": "छोटे किसानों को वार्षिक आय सहायता देने वाली कृत्रिम केंद्रीय योजना।",
                         "pa": "ਛੋਟੇ ਕਿਸਾਨਾਂ ਨੂੰ ਸਾਲਾਨਾ ਆਮਦਨ ਸਹਾਇਤਾ ਦੇਣ ਵਾਲੀ ਬਣਾਉਟੀ ਕੇਂਦਰੀ ਯੋਜਨਾ।"},
         "level": "central", "department": "Demo Department of Agriculture", "states": ["ALL"], "category": "agriculture",
         "benefit_type": "cash_transfer",
         "benefit_description": {"en": "₹6,000 per year in three instalments (synthetic figure).",
                                 "hi": "प्रति वर्ष ₹6,000 तीन किस्तों में (कृत्रिम आंकड़ा)।", "pa": "ਹਰ ਸਾਲ ₹6,000 ਤਿੰਨ ਕਿਸ਼ਤਾਂ ਵਿੱਚ (ਬਣਾਉਟੀ ਅੰਕੜਾ)।"},
         "last_verified": "2026-10-20",
         "required_documents": [_doc("land_record", "Land ownership record", "भूमि स्वामित्व अभिलेख", "ਜ਼ਮੀਨ ਮਾਲਕੀ ਰਿਕਾਰਡ", ["land_holding_acres"], clause=f"{sid}-C3-en"),
                                _doc("bank_passbook", "Bank passbook (own name)", "बैंक पासबुक (अपने नाम)", "ਬੈਂਕ ਪਾਸਬੁੱਕ (ਆਪਣੇ ਨਾਮ)", ["has_bank_account"], clause=f"{sid}-C3-en")],
         "application_process": {"en": ["Register at the village agriculture office.", "Submit the land record and bank details.", "Track instalments by SMS."],
                                 "hi": ["गाँव के कृषि कार्यालय में पंजीकरण करें।", "भूमि अभिलेख और बैंक विवरण जमा करें।", "किस्तों की जानकारी SMS से पाएं।"],
                                 "pa": ["ਪਿੰਡ ਦੇ ਖੇਤੀਬਾੜੀ ਦਫ਼ਤਰ ਵਿੱਚ ਰਜਿਸਟਰ ਕਰੋ।", "ਜ਼ਮੀਨ ਰਿਕਾਰਡ ਅਤੇ ਬੈਂਕ ਵੇਰਵੇ ਜਮ੍ਹਾਂ ਕਰੋ।", "ਕਿਸ਼ਤਾਂ ਦੀ ਜਾਣਕਾਰੀ SMS ਰਾਹੀਂ ਲਓ।"]},
         "target_group": {"occupation": ["farmer"], "state": ["ALL"]}},
        _clauses(sid, ["ALL"], "central", "agriculture", [
            ("benefit", "1. Benefit", {
                "en": "1. Under this scheme, eligible small farmer families receive income support of ₹6,000 per year, paid in three equal instalments into a bank account.",
                "hi": "1. इस योजना के अंतर्गत पात्र लघु किसान परिवारों को ₹6,000 प्रति वर्ष की आय सहायता तीन बराबर किस्तों में बैंक खाते में दी जाती है।",
                "pa": "1. ਇਸ ਯੋਜਨਾ ਅਧੀਨ ਯੋਗ ਛੋਟੇ ਕਿਸਾਨ ਪਰਿਵਾਰਾਂ ਨੂੰ ₹6,000 ਸਾਲਾਨਾ ਆਮਦਨ ਸਹਾਇਤਾ ਤਿੰਨ ਬਰਾਬਰ ਕਿਸ਼ਤਾਂ ਵਿੱਚ ਬੈਂਕ ਖਾਤੇ ਵਿੱਚ ਦਿੱਤੀ ਜਾਂਦੀ ਹੈ।"}),
            ("eligibility", "2. Eligibility", {
                "en": "2. The applicant must be a farmer who owns not more than 5 acres of cultivable land, must not be receiving any government pension, and must hold a bank account in their own name.",
                "hi": "2. आवेदक ऐसा किसान होना चाहिए जिसके पास 5 एकड़ से अधिक कृषि भूमि न हो, जिसे कोई सरकारी पेंशन न मिलती हो, और जिसके नाम पर बैंक खाता हो।",
                "pa": "2. ਬਿਨੈਕਾਰ ਅਜਿਹਾ ਕਿਸਾਨ ਹੋਣਾ ਚਾਹੀਦਾ ਹੈ ਜਿਸ ਕੋਲ 5 ਏਕੜ ਤੋਂ ਵੱਧ ਵਾਹੀਯੋਗ ਜ਼ਮੀਨ ਨਾ ਹੋਵੇ, ਜਿਸ ਨੂੰ ਕੋਈ ਸਰਕਾਰੀ ਪੈਨਸ਼ਨ ਨਾ ਮਿਲਦੀ ਹੋਵੇ, ਅਤੇ ਜਿਸ ਦੇ ਨਾਮ 'ਤੇ ਬੈਂਕ ਖਾਤਾ ਹੋਵੇ।"}),
            ("documents", "3. Documents", {
                "en": "3. Applicants must submit a land ownership record and the passbook of a bank account in their own name.",
                "hi": "3. आवेदकों को भूमि स्वामित्व अभिलेख और अपने नाम के बैंक खाते की पासबुक जमा करनी होगी।",
                "pa": "3. ਬਿਨੈਕਾਰਾਂ ਨੂੰ ਜ਼ਮੀਨ ਮਾਲਕੀ ਰਿਕਾਰਡ ਅਤੇ ਆਪਣੇ ਨਾਮ ਦੇ ਬੈਂਕ ਖਾਤੇ ਦੀ ਪਾਸਬੁੱਕ ਜਮ੍ਹਾਂ ਕਰਨੀ ਪਵੇਗੀ।"}),
            ("application", "4. How to apply", {
                "en": "4. Farmers apply by registering at the village agriculture office, which verifies land records before the first instalment.",
                "hi": "4. किसान गाँव के कृषि कार्यालय में पंजीकरण करके आवेदन करते हैं, जो पहली किस्त से पहले भूमि अभिलेख सत्यापित करता है।",
                "pa": "4. ਕਿਸਾਨ ਪਿੰਡ ਦੇ ਖੇਤੀਬਾੜੀ ਦਫ਼ਤਰ ਵਿੱਚ ਰਜਿਸਟਰ ਕਰਕੇ ਅਰਜ਼ੀ ਦਿੰਦੇ ਹਨ, ਜੋ ਪਹਿਲੀ ਕਿਸ਼ਤ ਤੋਂ ਪਹਿਲਾਂ ਜ਼ਮੀਨ ਰਿਕਾਰਡ ਦੀ ਤਸਦੀਕ ਕਰਦਾ ਹੈ।"})]),
        [_rule(sid, "R1", "occupation", "eq", "farmer", "G1", 2, {"en": "Occupation is farming", "hi": "व्यवसाय खेती है", "pa": "ਕਿੱਤਾ ਖੇਤੀ ਹੈ"}),
         _rule(sid, "R2", "land_holding_acres", "lte", 5, "G2", 2, {"en": "Owns at most 5 acres of cultivable land", "hi": "अधिकतम 5 एकड़ कृषि भूमि", "pa": "ਵੱਧ ਤੋਂ ਵੱਧ 5 ਏਕੜ ਵਾਹੀਯੋਗ ਜ਼ਮੀਨ"}, True, 0.05),
         _rule(sid, "R3", "receives_govt_pension", "is_false", None, "G3", 2, {"en": "Does not receive a government pension", "hi": "सरकारी पेंशन नहीं मिलती", "pa": "ਸਰਕਾਰੀ ਪੈਨਸ਼ਨ ਨਹੀਂ ਮਿਲਦੀ"}),
         _rule(sid, "R4", "has_bank_account", "is_true", None, "G4", 2, {"en": "Has a bank account in own name", "hi": "अपने नाम पर बैंक खाता है", "pa": "ਆਪਣੇ ਨਾਮ 'ਤੇ ਬੈਂਕ ਖਾਤਾ ਹੈ"})])

    # ---------------------------------------------------------------- DS2 Punjab old-age pension (Table III)
    sid = "DEMO-PB-OAP-01"
    add({"scheme_id": sid, "name": {"en": "Demo Punjab Old-Age Pension", "hi": "डेमो पंजाब वृद्धावस्था पेंशन", "pa": "ਡੈਮੋ ਪੰਜਾਬ ਬੁਢਾਪਾ ਪੈਨਸ਼ਨ"},
         "description": {"en": "Synthetic state pension for low-income senior residents of Punjab (mirrors the paper's Table III example).",
                         "hi": "पंजाब के कम आय वाले वरिष्ठ निवासियों के लिए कृत्रिम राज्य पेंशन।",
                         "pa": "ਪੰਜਾਬ ਦੇ ਘੱਟ ਆਮਦਨ ਵਾਲੇ ਬਜ਼ੁਰਗ ਵਸਨੀਕਾਂ ਲਈ ਬਣਾਉਟੀ ਰਾਜ ਪੈਨਸ਼ਨ।"},
         "level": "state", "department": "Demo Department of Social Security, Punjab", "states": ["Punjab"], "category": "social_security",
         "benefit_type": "pension",
         "benefit_description": {"en": "₹1,500 per month (synthetic figure).", "hi": "₹1,500 प्रति माह (कृत्रिम आंकड़ा)।", "pa": "₹1,500 ਪ੍ਰਤੀ ਮਹੀਨਾ (ਬਣਾਉਟੀ ਅੰਕੜਾ)।"},
         "last_verified": "2026-11-10",
         "required_documents": [_doc("income_certificate", "Income certificate", "आय प्रमाण पत्र", "ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ", ["annual_income"], clause=f"{sid}-C3-en"),
                                _doc("age_proof", "Proof of age", "आयु प्रमाण", "ਉਮਰ ਦਾ ਸਬੂਤ", ["age"], clause=f"{sid}-C3-en"),
                                _doc("residence_proof", "Proof of residence in Punjab", "पंजाब में निवास प्रमाण", "ਪੰਜਾਬ ਵਿੱਚ ਰਿਹਾਇਸ਼ ਦਾ ਸਬੂਤ", ["state"], clause=f"{sid}-C3-en")],
         "application_process": {"en": ["Collect the form from the Child Development Project Office or Sewa Kendra.", "Attach the income certificate and proof of age.", "Submit and keep the receipt."],
                                 "hi": ["सेवा केंद्र से फ़ॉर्म लें।", "आय प्रमाण पत्र और आयु प्रमाण संलग्न करें।", "जमा करके रसीद रखें।"],
                                 "pa": ["ਸੇਵਾ ਕੇਂਦਰ ਤੋਂ ਫ਼ਾਰਮ ਲਓ।", "ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ ਅਤੇ ਉਮਰ ਦਾ ਸਬੂਤ ਨਾਲ ਲਗਾਓ।", "ਜਮ੍ਹਾਂ ਕਰਕੇ ਰਸੀਦ ਰੱਖੋ।"]},
         "target_group": {"state": ["Punjab"]}},
        _clauses(sid, ["Punjab"], "state", "social_security", [
            ("benefit", "1. Pension amount", {
                "en": "1. An eligible senior citizen resident in Punjab receives an old-age pension of ₹1,500 per month.",
                "hi": "1. पंजाब में रहने वाले पात्र वरिष्ठ नागरिक को ₹1,500 प्रति माह वृद्धावस्था पेंशन मिलती है।",
                "pa": "1. ਪੰਜਾਬ ਵਿੱਚ ਰਹਿਣ ਵਾਲੇ ਯੋਗ ਬਜ਼ੁਰਗ ਨਾਗਰਿਕ ਨੂੰ ₹1,500 ਪ੍ਰਤੀ ਮਹੀਨਾ ਬੁਢਾਪਾ ਪੈਨਸ਼ਨ ਮਿਲਦੀ ਹੈ।"}),
            ("eligibility", "2. Who can apply", {
                "en": "2. The applicant must reside in Punjab, be at least 60 years old, have an annual family income not exceeding ₹2,00,000, and must not already receive a government pension.",
                "hi": "2. आवेदक पंजाब का निवासी हो, उसकी आयु कम से कम 60 वर्ष हो, वार्षिक पारिवारिक आय ₹2,00,000 से अधिक न हो, और उसे पहले से सरकारी पेंशन न मिलती हो।",
                "pa": "2. ਬਿਨੈਕਾਰ ਪੰਜਾਬ ਦਾ ਵਸਨੀਕ ਹੋਵੇ, ਉਸ ਦੀ ਉਮਰ ਘੱਟੋ-ਘੱਟ 60 ਸਾਲ ਹੋਵੇ, ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ ₹2,00,000 ਤੋਂ ਵੱਧ ਨਾ ਹੋਵੇ, ਅਤੇ ਉਸ ਨੂੰ ਪਹਿਲਾਂ ਸਰਕਾਰੀ ਪੈਨਸ਼ਨ ਨਾ ਮਿਲਦੀ ਹੋਵੇ।"}),
            ("documents", "3. Documents required", {
                "en": "3. The application must be accompanied by an income certificate issued within the last year, a proof of age and a proof of residence in Punjab.",
                "hi": "3. आवेदन के साथ पिछले एक वर्ष में जारी आय प्रमाण पत्र, आयु प्रमाण और पंजाब में निवास प्रमाण लगाना होगा।",
                "pa": "3. ਅਰਜ਼ੀ ਨਾਲ ਪਿਛਲੇ ਇੱਕ ਸਾਲ ਵਿੱਚ ਜਾਰੀ ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ, ਉਮਰ ਦਾ ਸਬੂਤ ਅਤੇ ਪੰਜਾਬ ਵਿੱਚ ਰਿਹਾਇਸ਼ ਦਾ ਸਬੂਤ ਲਗਾਉਣਾ ਲਾਜ਼ਮੀ ਹੈ।"}),
            ("application", "4. Application", {
                "en": "4. Applications are submitted at the nearest Sewa Kendra, and the pension is credited monthly to the applicant's bank account after verification.",
                "hi": "4. आवेदन निकटतम सेवा केंद्र में जमा होते हैं, और सत्यापन के बाद पेंशन हर महीने आवेदक के बैंक खाते में आती है।",
                "pa": "4. ਅਰਜ਼ੀਆਂ ਨੇੜਲੇ ਸੇਵਾ ਕੇਂਦਰ ਵਿੱਚ ਜਮ੍ਹਾਂ ਹੁੰਦੀਆਂ ਹਨ, ਅਤੇ ਤਸਦੀਕ ਤੋਂ ਬਾਅਦ ਪੈਨਸ਼ਨ ਹਰ ਮਹੀਨੇ ਬਿਨੈਕਾਰ ਦੇ ਬੈਂਕ ਖਾਤੇ ਵਿੱਚ ਆਉਂਦੀ ਹੈ।"})]),
        [_rule(sid, "R1", "state", "eq", "Punjab", "G1", 2, {"en": "Resides in Punjab", "hi": "पंजाब का निवासी", "pa": "ਪੰਜਾਬ ਦਾ ਵਸਨੀਕ"}),
         _rule(sid, "R2", "age", "gte", 60, "G2", 2, {"en": "Age is 60 or more", "hi": "आयु 60 वर्ष या अधिक", "pa": "ਉਮਰ 60 ਸਾਲ ਜਾਂ ਵੱਧ"}, True),
         _rule(sid, "R3", "annual_income", "lte", 200000, "G3", 2, {"en": "Annual family income at most ₹2,00,000", "hi": "वार्षिक पारिवारिक आय अधिकतम ₹2,00,000", "pa": "ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ ਵੱਧ ਤੋਂ ਵੱਧ ₹2,00,000"}, True, 0.10),
         _rule(sid, "R4", "receives_govt_pension", "is_false", None, "G4", 2, {"en": "Does not already receive a government pension", "hi": "पहले से सरकारी पेंशन नहीं मिलती", "pa": "ਪਹਿਲਾਂ ਸਰਕਾਰੀ ਪੈਨਸ਼ਨ ਨਹੀਂ ਮਿਲਦੀ"})])

    # ---------------------------------------------------------------- DS3 post-matric scholarship (OR group)
    sid = "DEMO-SCHOL-01"
    add({"scheme_id": sid, "name": {"en": "Demo Post-Matric Scholarship", "hi": "डेमो पोस्ट-मैट्रिक छात्रवृत्ति", "pa": "ਡੈਮੋ ਪੋਸਟ-ਮੈਟ੍ਰਿਕ ਵਜ਼ੀਫ਼ਾ"},
         "description": {"en": "Synthetic central scholarship for students after Class 10 from disadvantaged groups.",
                         "hi": "वंचित वर्गों के कक्षा 10 के बाद के विद्यार्थियों के लिए कृत्रिम केंद्रीय छात्रवृत्ति।",
                         "pa": "ਵਾਂਝੇ ਵਰਗਾਂ ਦੇ ਦਸਵੀਂ ਤੋਂ ਬਾਅਦ ਦੇ ਵਿਦਿਆਰਥੀਆਂ ਲਈ ਬਣਾਉਟੀ ਕੇਂਦਰੀ ਵਜ਼ੀਫ਼ਾ।"},
         "level": "central", "department": "Demo Ministry of Social Justice", "states": ["ALL"], "category": "education",
         "benefit_type": "scholarship",
         "benefit_description": {"en": "Tuition fees plus a monthly maintenance allowance (synthetic).", "hi": "ट्यूशन फ़ीस और मासिक भत्ता (कृत्रिम)।", "pa": "ਟਿਊਸ਼ਨ ਫ਼ੀਸ ਅਤੇ ਮਹੀਨਾਵਾਰ ਭੱਤਾ (ਬਣਾਉਟੀ)।"},
         "last_verified": "2026-06-01",
         "required_documents": [_doc("income_certificate", "Income certificate", "आय प्रमाण पत्र", "ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ", ["annual_income"], clause=f"{sid}-C3-en"),
                                _doc("category_certificate", "Category certificate (if applying under a category)", "वर्ग प्रमाण पत्र (यदि वर्ग के आधार पर)", "ਵਰਗ ਸਰਟੀਫਿਕੇਟ (ਜੇ ਵਰਗ ਅਧਾਰ 'ਤੇ)", ["category"], False, f"{sid}-C3-en"),
                                _doc("disability_certificate", "Disability certificate (if applying on that basis)", "दिव्यांगता प्रमाण पत्र (यदि उस आधार पर)", "ਅਪੰਗਤਾ ਸਰਟੀਫਿਕੇਟ (ਜੇ ਉਸ ਅਧਾਰ 'ਤੇ)", ["disability"], False, f"{sid}-C3-en"),
                                _doc("enrolment_proof", "Proof of enrolment", "नामांकन प्रमाण", "ਦਾਖ਼ਲੇ ਦਾ ਸਬੂਤ", ["is_student", "education_level"], clause=f"{sid}-C3-en")],
         "application_process": {"en": ["Apply online through the institution.", "Upload income and enrolment proof.", "The institution verifies and forwards."],
                                 "hi": ["संस्थान के माध्यम से ऑनलाइन आवेदन करें।", "आय और नामांकन प्रमाण अपलोड करें।", "संस्थान सत्यापित करके आगे भेजता है।"],
                                 "pa": ["ਸੰਸਥਾ ਰਾਹੀਂ ਆਨਲਾਈਨ ਅਰਜ਼ੀ ਦਿਓ।", "ਆਮਦਨ ਅਤੇ ਦਾਖ਼ਲੇ ਦਾ ਸਬੂਤ ਅਪਲੋਡ ਕਰੋ।", "ਸੰਸਥਾ ਤਸਦੀਕ ਕਰਕੇ ਅੱਗੇ ਭੇਜਦੀ ਹੈ।"]},
         "target_group": {"occupation": ["student"], "category": ["sc", "st", "obc"]}},
        _clauses(sid, ["ALL"], "central", "education", [
            ("benefit", "1. Benefit", {
                "en": "1. The scholarship pays the student's compulsory tuition fees and a monthly maintenance allowance for the duration of the course.",
                "hi": "1. छात्रवृत्ति पाठ्यक्रम की अवधि तक विद्यार्थी की अनिवार्य ट्यूशन फ़ीस और मासिक भरण-पोषण भत्ता देती है।",
                "pa": "1. ਵਜ਼ੀਫ਼ਾ ਕੋਰਸ ਦੀ ਮਿਆਦ ਤੱਕ ਵਿਦਿਆਰਥੀ ਦੀ ਲਾਜ਼ਮੀ ਟਿਊਸ਼ਨ ਫ਼ੀਸ ਅਤੇ ਮਹੀਨਾਵਾਰ ਗੁਜ਼ਾਰਾ ਭੱਤਾ ਦਿੰਦਾ ਹੈ।"}),
            ("eligibility", "2. Eligibility", {
                "en": "2. The applicant must be enrolled in a post-matric, undergraduate or postgraduate course, the annual family income must not exceed ₹2,50,000, and the applicant must belong to the SC, ST or OBC category or have a certified disability.",
                "hi": "2. आवेदक पोस्ट-मैट्रिक, स्नातक या स्नातकोत्तर पाठ्यक्रम में नामांकित हो, वार्षिक पारिवारिक आय ₹2,50,000 से अधिक न हो, और आवेदक एससी, एसटी या ओबीसी वर्ग का हो या उसके पास प्रमाणित दिव्यांगता हो।",
                "pa": "2. ਬਿਨੈਕਾਰ ਪੋਸਟ-ਮੈਟ੍ਰਿਕ, ਗ੍ਰੈਜੂਏਟ ਜਾਂ ਪੋਸਟ-ਗ੍ਰੈਜੂਏਟ ਕੋਰਸ ਵਿੱਚ ਦਾਖ਼ਲ ਹੋਵੇ, ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ ₹2,50,000 ਤੋਂ ਵੱਧ ਨਾ ਹੋਵੇ, ਅਤੇ ਬਿਨੈਕਾਰ ਐਸਸੀ, ਐਸਟੀ ਜਾਂ ਓਬੀਸੀ ਵਰਗ ਦਾ ਹੋਵੇ ਜਾਂ ਉਸ ਕੋਲ ਪ੍ਰਮਾਣਿਤ ਅਪੰਗਤਾ ਹੋਵੇ।"}),
            ("documents", "3. Documents", {
                "en": "3. Students must upload an income certificate, proof of enrolment, and the category or disability certificate on which the claim is based.",
                "hi": "3. विद्यार्थियों को आय प्रमाण पत्र, नामांकन प्रमाण, और जिस वर्ग या दिव्यांगता के आधार पर दावा है उसका प्रमाण पत्र अपलोड करना होगा।",
                "pa": "3. ਵਿਦਿਆਰਥੀਆਂ ਨੂੰ ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ, ਦਾਖ਼ਲੇ ਦਾ ਸਬੂਤ, ਅਤੇ ਜਿਸ ਵਰਗ ਜਾਂ ਅਪੰਗਤਾ ਦੇ ਅਧਾਰ 'ਤੇ ਦਾਅਵਾ ਹੈ ਉਸ ਦਾ ਸਰਟੀਫਿਕੇਟ ਅਪਲੋਡ ਕਰਨਾ ਪਵੇਗਾ।"}),
            ("application", "4. Application", {
                "en": "4. Applications are made online through the educational institution, which verifies enrolment before forwarding them.",
                "hi": "4. आवेदन शैक्षणिक संस्थान के माध्यम से ऑनलाइन किए जाते हैं, जो आगे भेजने से पहले नामांकन सत्यापित करता है।",
                "pa": "4. ਅਰਜ਼ੀਆਂ ਵਿਦਿਅਕ ਸੰਸਥਾ ਰਾਹੀਂ ਆਨਲਾਈਨ ਦਿੱਤੀਆਂ ਜਾਂਦੀਆਂ ਹਨ, ਜੋ ਅੱਗੇ ਭੇਜਣ ਤੋਂ ਪਹਿਲਾਂ ਦਾਖ਼ਲੇ ਦੀ ਤਸਦੀਕ ਕਰਦੀ ਹੈ।"})]),
        [_rule(sid, "R1", "is_student", "is_true", None, "G1", 2, {"en": "Currently enrolled as a student", "hi": "वर्तमान में नामांकित विद्यार्थी", "pa": "ਇਸ ਵੇਲੇ ਦਾਖ਼ਲ ਵਿਦਿਆਰਥੀ"}),
         _rule(sid, "R2", "education_level", "in", ["post_matric", "undergraduate", "postgraduate"], "G2", 2, {"en": "Course is post-matric, undergraduate or postgraduate", "hi": "पाठ्यक्रम पोस्ट-मैट्रिक, स्नातक या स्नातकोत्तर", "pa": "ਕੋਰਸ ਪੋਸਟ-ਮੈਟ੍ਰਿਕ, ਗ੍ਰੈਜੂਏਟ ਜਾਂ ਪੋਸਟ-ਗ੍ਰੈਜੂਏਟ"}),
         _rule(sid, "R3", "annual_income", "lte", 250000, "G3", 2, {"en": "Annual family income at most ₹2,50,000", "hi": "वार्षिक पारिवारिक आय अधिकतम ₹2,50,000", "pa": "ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ ਵੱਧ ਤੋਂ ਵੱਧ ₹2,50,000"}, True, 0.10),
         _rule(sid, "R4a", "category", "in", ["sc", "st", "obc"], "G4", 2, {"en": "Belongs to SC, ST or OBC category", "hi": "एससी, एसटी या ओबीसी वर्ग", "pa": "ਐਸਸੀ, ਐਸਟੀ ਜਾਂ ਓਬੀਸੀ ਵਰਗ"}, True),
         _rule(sid, "R4b", "disability", "is_true", None, "G4", 2, {"en": "OR has a certified disability", "hi": "या प्रमाणित दिव्यांगता", "pa": "ਜਾਂ ਪ੍ਰਮਾਣਿਤ ਅਪੰਗਤਾ"}, True)])

    # ---------------------------------------------------------------- DS4 Punjab widow pension
    sid = "DEMO-PB-WID-01"
    add({"scheme_id": sid, "name": {"en": "Demo Punjab Widow Support Pension", "hi": "डेमो पंजाब विधवा सहायता पेंशन", "pa": "ਡੈਮੋ ਪੰਜਾਬ ਵਿਧਵਾ ਸਹਾਇਤਾ ਪੈਨਸ਼ਨ"},
         "description": {"en": "Synthetic state pension for widowed women with low income in Punjab.", "hi": "पंजाब में कम आय वाली विधवा महिलाओं के लिए कृत्रिम राज्य पेंशन।",
                         "pa": "ਪੰਜਾਬ ਵਿੱਚ ਘੱਟ ਆਮਦਨ ਵਾਲੀਆਂ ਵਿਧਵਾ ਔਰਤਾਂ ਲਈ ਬਣਾਉਟੀ ਰਾਜ ਪੈਨਸ਼ਨ।"},
         "level": "state", "department": "Demo Department of Social Security, Punjab", "states": ["Punjab"], "category": "social_security",
         "benefit_type": "pension",
         "benefit_description": {"en": "₹1,500 per month (synthetic figure).", "hi": "₹1,500 प्रति माह (कृत्रिम आंकड़ा)।", "pa": "₹1,500 ਪ੍ਰਤੀ ਮਹੀਨਾ (ਬਣਾਉਟੀ ਅੰਕੜਾ)।"},
         "last_verified": "2025-09-01",
         "required_documents": [_doc("income_certificate", "Income certificate", "आय प्रमाण पत्र", "ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ", ["annual_income"], clause=f"{sid}-C3-en"),
                                _doc("death_certificate", "Husband's death certificate", "पति का मृत्यु प्रमाण पत्र", "ਪਤੀ ਦਾ ਮੌਤ ਸਰਟੀਫਿਕੇਟ", ["marital_status"], clause=f"{sid}-C3-en")],
         "application_process": {"en": ["Apply at the Sewa Kendra.", "Attach the documents listed.", "Verification by the district social security officer."],
                                 "hi": ["सेवा केंद्र में आवेदन करें।", "सूचीबद्ध दस्तावेज़ लगाएं।", "ज़िला सामाजिक सुरक्षा अधिकारी द्वारा सत्यापन।"],
                                 "pa": ["ਸੇਵਾ ਕੇਂਦਰ ਵਿੱਚ ਅਰਜ਼ੀ ਦਿਓ।", "ਸੂਚੀਬੱਧ ਦਸਤਾਵੇਜ਼ ਲਗਾਓ।", "ਜ਼ਿਲ੍ਹਾ ਸਮਾਜਿਕ ਸੁਰੱਖਿਆ ਅਫ਼ਸਰ ਵੱਲੋਂ ਤਸਦੀਕ।"]},
         "target_group": {"gender": ["female"], "state": ["Punjab"]}},
        _clauses(sid, ["Punjab"], "state", "social_security", [
            ("benefit", "1. Benefit", {
                "en": "1. A widowed woman resident in Punjab who qualifies receives a monthly pension of ₹1,500.",
                "hi": "1. पंजाब में रहने वाली पात्र विधवा महिला को ₹1,500 मासिक पेंशन मिलती है।",
                "pa": "1. ਪੰਜਾਬ ਵਿੱਚ ਰਹਿਣ ਵਾਲੀ ਯੋਗ ਵਿਧਵਾ ਔਰਤ ਨੂੰ ₹1,500 ਮਹੀਨਾਵਾਰ ਪੈਨਸ਼ਨ ਮਿਲਦੀ ਹੈ।"}),
            ("eligibility", "2. Eligibility", {
                "en": "2. The applicant must be a widowed woman aged 18 years or more, resident in Punjab, with an annual family income not exceeding ₹1,00,000.",
                "hi": "2. आवेदक 18 वर्ष या अधिक आयु की विधवा महिला हो, पंजाब की निवासी हो, और वार्षिक पारिवारिक आय ₹1,00,000 से अधिक न हो।",
                "pa": "2. ਬਿਨੈਕਾਰ 18 ਸਾਲ ਜਾਂ ਵੱਧ ਉਮਰ ਦੀ ਵਿਧਵਾ ਔਰਤ ਹੋਵੇ, ਪੰਜਾਬ ਦੀ ਵਸਨੀਕ ਹੋਵੇ, ਅਤੇ ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ ₹1,00,000 ਤੋਂ ਵੱਧ ਨਾ ਹੋਵੇ।"}),
            ("documents", "3. Documents", {
                "en": "3. An income certificate and the husband's death certificate must be attached to the application.",
                "hi": "3. आवेदन के साथ आय प्रमाण पत्र और पति का मृत्यु प्रमाण पत्र लगाना होगा।",
                "pa": "3. ਅਰਜ਼ੀ ਨਾਲ ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ ਅਤੇ ਪਤੀ ਦਾ ਮੌਤ ਸਰਟੀਫਿਕੇਟ ਲਗਾਉਣਾ ਪਵੇਗਾ।"}),
            ("application", "4. Application", {
                "en": "4. The application is submitted at a Sewa Kendra and verified by the district social security officer.",
                "hi": "4. आवेदन सेवा केंद्र में जमा होता है और ज़िला सामाजिक सुरक्षा अधिकारी उसका सत्यापन करते हैं।",
                "pa": "4. ਅਰਜ਼ੀ ਸੇਵਾ ਕੇਂਦਰ ਵਿੱਚ ਜਮ੍ਹਾਂ ਹੁੰਦੀ ਹੈ ਅਤੇ ਜ਼ਿਲ੍ਹਾ ਸਮਾਜਿਕ ਸੁਰੱਖਿਆ ਅਫ਼ਸਰ ਉਸ ਦੀ ਤਸਦੀਕ ਕਰਦਾ ਹੈ।"})]),
        [_rule(sid, "R1", "gender", "eq", "female", "G1", 2, {"en": "Applicant is a woman", "hi": "आवेदक महिला है", "pa": "ਬਿਨੈਕਾਰ ਔਰਤ ਹੈ"}),
         _rule(sid, "R2", "marital_status", "eq", "widowed", "G2", 2, {"en": "Applicant is widowed", "hi": "आवेदक विधवा है", "pa": "ਬਿਨੈਕਾਰ ਵਿਧਵਾ ਹੈ"}),
         _rule(sid, "R3", "age", "gte", 18, "G3", 2, {"en": "Age is 18 or more", "hi": "आयु 18 वर्ष या अधिक", "pa": "ਉਮਰ 18 ਸਾਲ ਜਾਂ ਵੱਧ"}, True),
         _rule(sid, "R4", "state", "eq", "Punjab", "G4", 2, {"en": "Resides in Punjab", "hi": "पंजाब की निवासी", "pa": "ਪੰਜਾਬ ਦੀ ਵਸਨੀਕ"}),
         _rule(sid, "R5", "annual_income", "lte", 100000, "G5", 2, {"en": "Annual family income at most ₹1,00,000", "hi": "वार्षिक पारिवारिक आय अधिकतम ₹1,00,000", "pa": "ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ ਵੱਧ ਤੋਂ ਵੱਧ ₹1,00,000"}, True, 0.10)])

    # ---------------------------------------------------------------- DS5 health insurance (OR group)
    sid = "DEMO-HEALTH-01"
    add({"scheme_id": sid, "name": {"en": "Demo Family Health Cover", "hi": "डेमो पारिवारिक स्वास्थ्य कवर", "pa": "ਡੈਮੋ ਪਰਿਵਾਰਕ ਸਿਹਤ ਕਵਰ"},
         "description": {"en": "Synthetic central hospital-insurance scheme for low-income and labouring families.",
                         "hi": "कम आय और मजदूर परिवारों के लिए कृत्रिम केंद्रीय अस्पताल बीमा योजना।", "pa": "ਘੱਟ ਆਮਦਨ ਅਤੇ ਮਜ਼ਦੂਰ ਪਰਿਵਾਰਾਂ ਲਈ ਬਣਾਉਟੀ ਕੇਂਦਰੀ ਹਸਪਤਾਲ ਬੀਮਾ ਯੋਜਨਾ।"},
         "level": "central", "department": "Demo Ministry of Health", "states": ["ALL"], "category": "health", "benefit_type": "insurance",
         "benefit_description": {"en": "Hospital cover up to ₹5,00,000 per family per year (synthetic).", "hi": "प्रति परिवार प्रति वर्ष ₹5,00,000 तक अस्पताल कवर (कृत्रिम)।",
                                 "pa": "ਹਰ ਪਰਿਵਾਰ ਲਈ ਸਾਲਾਨਾ ₹5,00,000 ਤੱਕ ਹਸਪਤਾਲ ਕਵਰ (ਬਣਾਉਟੀ)।"},
         "last_verified": "2026-08-15",
         "required_documents": [_doc("income_certificate", "Income certificate or labour registration", "आय प्रमाण पत्र या श्रमिक पंजीकरण", "ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ ਜਾਂ ਕਿਰਤ ਰਜਿਸਟ੍ਰੇਸ਼ਨ", ["annual_income", "occupation"], clause=f"{sid}-C3-en")],
         "application_process": {"en": ["Visit an empanelled hospital help desk.", "Show the income certificate or labour card.", "Receive the family health card."],
                                 "hi": ["सूचीबद्ध अस्पताल के सहायता केंद्र जाएं।", "आय प्रमाण पत्र या श्रमिक कार्ड दिखाएं।", "पारिवारिक स्वास्थ्य कार्ड प्राप्त करें।"],
                                 "pa": ["ਸੂਚੀਬੱਧ ਹਸਪਤਾਲ ਦੇ ਸਹਾਇਤਾ ਕੇਂਦਰ ਜਾਓ।", "ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ ਜਾਂ ਕਿਰਤ ਕਾਰਡ ਦਿਖਾਓ।", "ਪਰਿਵਾਰਕ ਸਿਹਤ ਕਾਰਡ ਲਓ।"]},
         "target_group": {"occupation": ["labourer", "artisan"]}},
        _clauses(sid, ["ALL"], "central", "health", [
            ("benefit", "1. Cover", {
                "en": "1. Each eligible family is covered for hospital treatment up to ₹5,00,000 per year at empanelled hospitals, without payment at the time of treatment.",
                "hi": "1. प्रत्येक पात्र परिवार को सूचीबद्ध अस्पतालों में प्रति वर्ष ₹5,00,000 तक का अस्पताल उपचार बिना भुगतान के मिलता है।",
                "pa": "1. ਹਰ ਯੋਗ ਪਰਿਵਾਰ ਨੂੰ ਸੂਚੀਬੱਧ ਹਸਪਤਾਲਾਂ ਵਿੱਚ ਸਾਲਾਨਾ ₹5,00,000 ਤੱਕ ਦਾ ਹਸਪਤਾਲ ਇਲਾਜ ਬਿਨਾਂ ਭੁਗਤਾਨ ਮਿਲਦਾ ਹੈ।"}),
            ("eligibility", "2. Eligibility", {
                "en": "2. A family qualifies if its annual income does not exceed ₹3,00,000 or if the applicant works as a labourer, and the applicant is between 18 and 70 years of age.",
                "hi": "2. परिवार पात्र है यदि उसकी वार्षिक आय ₹3,00,000 से अधिक नहीं है या आवेदक मजदूर के रूप में काम करता है, और आवेदक की आयु 18 से 70 वर्ष के बीच है।",
                "pa": "2. ਪਰਿਵਾਰ ਯੋਗ ਹੈ ਜੇ ਉਸ ਦੀ ਸਾਲਾਨਾ ਆਮਦਨ ₹3,00,000 ਤੋਂ ਵੱਧ ਨਹੀਂ ਜਾਂ ਬਿਨੈਕਾਰ ਮਜ਼ਦੂਰ ਵਜੋਂ ਕੰਮ ਕਰਦਾ ਹੈ, ਅਤੇ ਬਿਨੈਕਾਰ ਦੀ ਉਮਰ 18 ਤੋਂ 70 ਸਾਲ ਦੇ ਵਿਚਕਾਰ ਹੈ।"}),
            ("documents", "3. Documents", {
                "en": "3. Families show either an income certificate or a labour registration card at the hospital help desk.",
                "hi": "3. परिवार अस्पताल सहायता केंद्र पर आय प्रमाण पत्र या श्रमिक पंजीकरण कार्ड दिखाते हैं।",
                "pa": "3. ਪਰਿਵਾਰ ਹਸਪਤਾਲ ਸਹਾਇਤਾ ਕੇਂਦਰ 'ਤੇ ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ ਜਾਂ ਕਿਰਤ ਰਜਿਸਟ੍ਰੇਸ਼ਨ ਕਾਰਡ ਦਿਖਾਉਂਦੇ ਹਨ।"}),
            ("application", "4. Enrolment", {
                "en": "4. Enrolment is done at the help desk of any empanelled hospital, which issues a family health card.",
                "hi": "4. किसी भी सूचीबद्ध अस्पताल के सहायता केंद्र पर नामांकन होता है, जो पारिवारिक स्वास्थ्य कार्ड जारी करता है।",
                "pa": "4. ਕਿਸੇ ਵੀ ਸੂਚੀਬੱਧ ਹਸਪਤਾਲ ਦੇ ਸਹਾਇਤਾ ਕੇਂਦਰ 'ਤੇ ਨਾਮਾਂਕਣ ਹੁੰਦਾ ਹੈ, ਜੋ ਪਰਿਵਾਰਕ ਸਿਹਤ ਕਾਰਡ ਜਾਰੀ ਕਰਦਾ ਹੈ।"})]),
        [_rule(sid, "R1a", "annual_income", "lte", 300000, "G1", 2, {"en": "Annual family income at most ₹3,00,000", "hi": "वार्षिक पारिवारिक आय अधिकतम ₹3,00,000", "pa": "ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ ਵੱਧ ਤੋਂ ਵੱਧ ₹3,00,000"}, True, 0.10),
         _rule(sid, "R1b", "occupation", "eq", "labourer", "G1", 2, {"en": "OR works as a labourer", "hi": "या मजदूर के रूप में काम करता है", "pa": "ਜਾਂ ਮਜ਼ਦੂਰ ਵਜੋਂ ਕੰਮ ਕਰਦਾ ਹੈ"}),
         _rule(sid, "R2", "age", "between", [18, 70], "G2", 2, {"en": "Age between 18 and 70", "hi": "आयु 18 से 70 वर्ष", "pa": "ਉਮਰ 18 ਤੋਂ 70 ਸਾਲ"}, True)])

    # ---------------------------------------------------------------- DS6 disability assistance
    sid = "DEMO-DIS-01"
    add({"scheme_id": sid, "name": {"en": "Demo Disability Assistance Allowance", "hi": "डेमो दिव्यांग सहायता भत्ता", "pa": "ਡੈਮੋ ਅਪੰਗਤਾ ਸਹਾਇਤਾ ਭੱਤਾ"},
         "description": {"en": "Synthetic central monthly allowance for persons with a certified disability of 40% or more.",
                         "hi": "40% या अधिक प्रमाणित दिव्यांगता वाले व्यक्तियों के लिए कृत्रिम केंद्रीय मासिक भत्ता।",
                         "pa": "40% ਜਾਂ ਵੱਧ ਪ੍ਰਮਾਣਿਤ ਅਪੰਗਤਾ ਵਾਲੇ ਵਿਅਕਤੀਆਂ ਲਈ ਬਣਾਉਟੀ ਕੇਂਦਰੀ ਮਹੀਨਾਵਾਰ ਭੱਤਾ।"},
         "level": "central", "department": "Demo Department of Disability Affairs", "states": ["ALL"], "category": "social_security",
         "benefit_type": "cash_transfer",
         "benefit_description": {"en": "₹1,000 per month (synthetic figure).", "hi": "₹1,000 प्रति माह (कृत्रिम आंकड़ा)।", "pa": "₹1,000 ਪ੍ਰਤੀ ਮਹੀਨਾ (ਬਣਾਉਟੀ ਅੰਕੜਾ)।"},
         "last_verified": "2026-03-30",
         "required_documents": [_doc("disability_certificate", "Disability certificate", "दिव्यांगता प्रमाण पत्र", "ਅਪੰਗਤਾ ਸਰਟੀਫਿਕੇਟ", ["disability", "disability_percent"], clause=f"{sid}-C3-en"),
                                _doc("income_certificate", "Income certificate", "आय प्रमाण पत्र", "ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ", ["annual_income"], clause=f"{sid}-C3-en")],
         "application_process": {"en": ["Apply at the district social welfare office.", "Attach both certificates.", "Allowance is credited monthly."],
                                 "hi": ["ज़िला समाज कल्याण कार्यालय में आवेदन करें।", "दोनों प्रमाण पत्र लगाएं।", "भत्ता हर महीने जमा होता है।"],
                                 "pa": ["ਜ਼ਿਲ੍ਹਾ ਸਮਾਜ ਭਲਾਈ ਦਫ਼ਤਰ ਵਿੱਚ ਅਰਜ਼ੀ ਦਿਓ।", "ਦੋਵੇਂ ਸਰਟੀਫਿਕੇਟ ਲਗਾਓ।", "ਭੱਤਾ ਹਰ ਮਹੀਨੇ ਜਮ੍ਹਾਂ ਹੁੰਦਾ ਹੈ।"]},
         "target_group": {}},
        _clauses(sid, ["ALL"], "central", "social_security", [
            ("benefit", "1. Allowance", {
                "en": "1. A person with a qualifying disability receives an allowance of ₹1,000 per month.",
                "hi": "1. पात्र दिव्यांगता वाले व्यक्ति को ₹1,000 प्रति माह का भत्ता मिलता है।",
                "pa": "1. ਯੋਗ ਅਪੰਗਤਾ ਵਾਲੇ ਵਿਅਕਤੀ ਨੂੰ ₹1,000 ਪ੍ਰਤੀ ਮਹੀਨਾ ਭੱਤਾ ਮਿਲਦਾ ਹੈ।"}),
            ("eligibility", "2. Eligibility", {
                "en": "2. The applicant must have a certified disability of at least 40 percent and an annual family income not exceeding ₹3,00,000.",
                "hi": "2. आवेदक के पास कम से कम 40 प्रतिशत प्रमाणित दिव्यांगता हो और वार्षिक पारिवारिक आय ₹3,00,000 से अधिक न हो।",
                "pa": "2. ਬਿਨੈਕਾਰ ਕੋਲ ਘੱਟੋ-ਘੱਟ 40 ਪ੍ਰਤੀਸ਼ਤ ਪ੍ਰਮਾਣਿਤ ਅਪੰਗਤਾ ਹੋਵੇ ਅਤੇ ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ ₹3,00,000 ਤੋਂ ਵੱਧ ਨਾ ਹੋਵੇ।"}),
            ("documents", "3. Documents", {
                "en": "3. A disability certificate stating the percentage of disability and an income certificate are required.",
                "hi": "3. दिव्यांगता प्रतिशत दर्शाने वाला दिव्यांगता प्रमाण पत्र और आय प्रमाण पत्र आवश्यक हैं।",
                "pa": "3. ਅਪੰਗਤਾ ਪ੍ਰਤੀਸ਼ਤ ਦੱਸਣ ਵਾਲਾ ਅਪੰਗਤਾ ਸਰਟੀਫਿਕੇਟ ਅਤੇ ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ ਲੋੜੀਂਦੇ ਹਨ।"}),
            ("application", "4. Application", {
                "en": "4. Applications are made at the district social welfare office.",
                "hi": "4. आवेदन ज़िला समाज कल्याण कार्यालय में किए जाते हैं।",
                "pa": "4. ਅਰਜ਼ੀਆਂ ਜ਼ਿਲ੍ਹਾ ਸਮਾਜ ਭਲਾਈ ਦਫ਼ਤਰ ਵਿੱਚ ਦਿੱਤੀਆਂ ਜਾਂਦੀਆਂ ਹਨ।"})]),
        [_rule(sid, "R1", "disability", "is_true", None, "G1", 2, {"en": "Has a certified disability", "hi": "प्रमाणित दिव्यांगता है", "pa": "ਪ੍ਰਮਾਣਿਤ ਅਪੰਗਤਾ ਹੈ"}, True),
         _rule(sid, "R2", "disability_percent", "gte", 40, "G2", 2, {"en": "Disability of at least 40%", "hi": "कम से कम 40% दिव्यांगता", "pa": "ਘੱਟੋ-ਘੱਟ 40% ਅਪੰਗਤਾ"}, True, 0.0),
         _rule(sid, "R3", "annual_income", "lte", 300000, "G3", 2, {"en": "Annual family income at most ₹3,00,000", "hi": "वार्षिक पारिवारिक आय अधिकतम ₹3,00,000", "pa": "ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ ਵੱਧ ਤੋਂ ਵੱਧ ₹3,00,000"}, True, 0.10)])

    # ---------------------------------------------------------------- DS7 Punjab skill stipend
    sid = "DEMO-PB-SKILL-01"
    add({"scheme_id": sid, "name": {"en": "Demo Punjab Youth Skill Training Stipend", "hi": "डेमो पंजाब युवा कौशल प्रशिक्षण वजीफ़ा", "pa": "ਡੈਮੋ ਪੰਜਾਬ ਨੌਜਵਾਨ ਹੁਨਰ ਸਿਖਲਾਈ ਵਜ਼ੀਫ਼ਾ"},
         "description": {"en": "Synthetic state stipend for unemployed young people in Punjab who join a skill course.",
                         "hi": "कौशल पाठ्यक्रम में शामिल होने वाले पंजाब के बेरोजगार युवाओं के लिए कृत्रिम राज्य वजीफ़ा।",
                         "pa": "ਹੁਨਰ ਕੋਰਸ ਵਿੱਚ ਸ਼ਾਮਲ ਹੋਣ ਵਾਲੇ ਪੰਜਾਬ ਦੇ ਬੇਰੁਜ਼ਗਾਰ ਨੌਜਵਾਨਾਂ ਲਈ ਬਣਾਉਟੀ ਰਾਜ ਵਜ਼ੀਫ਼ਾ।"},
         "level": "state", "department": "Demo Department of Employment, Punjab", "states": ["Punjab"], "category": "employment",
         "benefit_type": "training",
         "benefit_description": {"en": "Free training plus ₹2,500 per month during the course (synthetic).", "hi": "मुफ़्त प्रशिक्षण और पाठ्यक्रम के दौरान ₹2,500 प्रति माह (कृत्रिम)।",
                                 "pa": "ਮੁਫ਼ਤ ਸਿਖਲਾਈ ਅਤੇ ਕੋਰਸ ਦੌਰਾਨ ₹2,500 ਪ੍ਰਤੀ ਮਹੀਨਾ (ਬਣਾਉਟੀ)।"},
         "last_verified": "2026-09-05",
         "required_documents": [_doc("residence_proof", "Proof of residence in Punjab", "पंजाब में निवास प्रमाण", "ਪੰਜਾਬ ਵਿੱਚ ਰਿਹਾਇਸ਼ ਦਾ ਸਬੂਤ", ["state"], clause=f"{sid}-C3-en"),
                                _doc("age_proof", "Proof of age", "आयु प्रमाण", "ਉਮਰ ਦਾ ਸਬੂਤ", ["age"], clause=f"{sid}-C3-en")],
         "application_process": {"en": ["Register at the district employment bureau.", "Choose a training course.", "Stipend paid monthly while attending."],
                                 "hi": ["ज़िला रोजगार ब्यूरो में पंजीकरण करें।", "प्रशिक्षण पाठ्यक्रम चुनें।", "उपस्थिति के दौरान हर महीने वजीफ़ा।"],
                                 "pa": ["ਜ਼ਿਲ੍ਹਾ ਰੁਜ਼ਗਾਰ ਬਿਊਰੋ ਵਿੱਚ ਰਜਿਸਟਰ ਕਰੋ।", "ਸਿਖਲਾਈ ਕੋਰਸ ਚੁਣੋ।", "ਹਾਜ਼ਰੀ ਦੌਰਾਨ ਹਰ ਮਹੀਨੇ ਵਜ਼ੀਫ਼ਾ।"]},
         "target_group": {"occupation": ["unemployed", "labourer"], "state": ["Punjab"]}},
        _clauses(sid, ["Punjab"], "state", "employment", [
            ("benefit", "1. Benefit", {
                "en": "1. Selected candidates receive free skill training and a stipend of ₹2,500 per month while attending the course.",
                "hi": "1. चयनित उम्मीदवारों को मुफ़्त कौशल प्रशिक्षण और पाठ्यक्रम में उपस्थित रहने तक ₹2,500 प्रति माह वजीफ़ा मिलता है।",
                "pa": "1. ਚੁਣੇ ਗਏ ਉਮੀਦਵਾਰਾਂ ਨੂੰ ਮੁਫ਼ਤ ਹੁਨਰ ਸਿਖਲਾਈ ਅਤੇ ਕੋਰਸ ਵਿੱਚ ਹਾਜ਼ਰ ਰਹਿਣ ਤੱਕ ₹2,500 ਪ੍ਰਤੀ ਮਹੀਨਾ ਵਜ਼ੀਫ਼ਾ ਮਿਲਦਾ ਹੈ।"}),
            ("eligibility", "2. Eligibility", {
                "en": "2. The applicant must be between 18 and 35 years old, resident in Punjab, and either unemployed or working as a daily-wage labourer.",
                "hi": "2. आवेदक की आयु 18 से 35 वर्ष के बीच हो, वह पंजाब का निवासी हो, और बेरोजगार हो या दिहाड़ी मजदूर के रूप में काम करता हो।",
                "pa": "2. ਬਿਨੈਕਾਰ ਦੀ ਉਮਰ 18 ਤੋਂ 35 ਸਾਲ ਦੇ ਵਿਚਕਾਰ ਹੋਵੇ, ਉਹ ਪੰਜਾਬ ਦਾ ਵਸਨੀਕ ਹੋਵੇ, ਅਤੇ ਬੇਰੁਜ਼ਗਾਰ ਹੋਵੇ ਜਾਂ ਦਿਹਾੜੀਦਾਰ ਮਜ਼ਦੂਰ ਵਜੋਂ ਕੰਮ ਕਰਦਾ ਹੋਵੇ।"}),
            ("documents", "3. Documents", {
                "en": "3. Candidates must present proof of residence in Punjab and proof of age at registration.",
                "hi": "3. उम्मीदवारों को पंजीकरण के समय पंजाब में निवास प्रमाण और आयु प्रमाण दिखाना होगा।",
                "pa": "3. ਉਮੀਦਵਾਰਾਂ ਨੂੰ ਰਜਿਸਟ੍ਰੇਸ਼ਨ ਸਮੇਂ ਪੰਜਾਬ ਵਿੱਚ ਰਿਹਾਇਸ਼ ਦਾ ਸਬੂਤ ਅਤੇ ਉਮਰ ਦਾ ਸਬੂਤ ਦਿਖਾਉਣਾ ਪਵੇਗਾ।"}),
            ("application", "4. Registration", {
                "en": "4. Candidates register at the district employment bureau and choose a course from the approved list.",
                "hi": "4. उम्मीदवार ज़िला रोजगार ब्यूरो में पंजीकरण करते हैं और स्वीकृत सूची से पाठ्यक्रम चुनते हैं।",
                "pa": "4. ਉਮੀਦਵਾਰ ਜ਼ਿਲ੍ਹਾ ਰੁਜ਼ਗਾਰ ਬਿਊਰੋ ਵਿੱਚ ਰਜਿਸਟਰ ਕਰਦੇ ਹਨ ਅਤੇ ਮਨਜ਼ੂਰ ਸੂਚੀ ਵਿੱਚੋਂ ਕੋਰਸ ਚੁਣਦੇ ਹਨ।"})]),
        [_rule(sid, "R1", "age", "between", [18, 35], "G1", 2, {"en": "Age between 18 and 35", "hi": "आयु 18 से 35 वर्ष", "pa": "ਉਮਰ 18 ਤੋਂ 35 ਸਾਲ"}, True),
         _rule(sid, "R2", "state", "eq", "Punjab", "G2", 2, {"en": "Resides in Punjab", "hi": "पंजाब का निवासी", "pa": "ਪੰਜਾਬ ਦਾ ਵਸਨੀਕ"}),
         _rule(sid, "R3", "occupation", "in", ["unemployed", "labourer"], "G3", 2, {"en": "Unemployed or a daily-wage labourer", "hi": "बेरोजगार या दिहाड़ी मजदूर", "pa": "ਬੇਰੁਜ਼ਗਾਰ ਜਾਂ ਦਿਹਾੜੀਦਾਰ ਮਜ਼ਦੂਰ"})])

    # ---------------------------------------------------------------- DS8 Haryana girl student bicycle (out-of-state filter test)
    sid = "DEMO-HR-CYCLE-01"
    add({"scheme_id": sid, "name": {"en": "Demo Haryana School Girls Bicycle Scheme", "hi": "डेमो हरियाणा छात्रा साइकिल योजना", "pa": "ਡੈਮੋ ਹਰਿਆਣਾ ਵਿਦਿਆਰਥਣ ਸਾਈਕਲ ਯੋਜਨਾ"},
         "description": {"en": "Synthetic Haryana scheme giving bicycles to girl students in school.", "hi": "स्कूल में पढ़ने वाली छात्राओं को साइकिल देने वाली कृत्रिम हरियाणा योजना।",
                         "pa": "ਸਕੂਲ ਵਿੱਚ ਪੜ੍ਹਦੀਆਂ ਵਿਦਿਆਰਥਣਾਂ ਨੂੰ ਸਾਈਕਲ ਦੇਣ ਵਾਲੀ ਬਣਾਉਟੀ ਹਰਿਆਣਾ ਯੋਜਨਾ।"},
         "level": "state", "department": "Demo Department of School Education, Haryana", "states": ["Haryana"], "category": "education",
         "benefit_type": "in_kind",
         "benefit_description": {"en": "One bicycle (synthetic).", "hi": "एक साइकिल (कृत्रिम)।", "pa": "ਇੱਕ ਸਾਈਕਲ (ਬਣਾਉਟੀ)।"},
         "last_verified": "2026-07-12",
         "required_documents": [_doc("enrolment_proof", "School enrolment certificate", "स्कूल नामांकन प्रमाण पत्र", "ਸਕੂਲ ਦਾਖ਼ਲਾ ਸਰਟੀਫਿਕੇਟ", ["is_student", "education_level"], clause=f"{sid}-C3-en")],
         "application_process": {"en": ["The school submits the list of eligible students."], "hi": ["स्कूल पात्र छात्राओं की सूची भेजता है।"], "pa": ["ਸਕੂਲ ਯੋਗ ਵਿਦਿਆਰਥਣਾਂ ਦੀ ਸੂਚੀ ਭੇਜਦਾ ਹੈ।"]},
         "target_group": {"gender": ["female"], "occupation": ["student"], "state": ["Haryana"]}},
        _clauses(sid, ["Haryana"], "state", "education", [
            ("benefit", "1. Benefit", {
                "en": "1. Each eligible girl student receives one bicycle to travel to school.",
                "hi": "1. प्रत्येक पात्र छात्रा को स्कूल आने-जाने के लिए एक साइकिल मिलती है।",
                "pa": "1. ਹਰ ਯੋਗ ਵਿਦਿਆਰਥਣ ਨੂੰ ਸਕੂਲ ਆਉਣ-ਜਾਣ ਲਈ ਇੱਕ ਸਾਈਕਲ ਮਿਲਦਾ ਹੈ।"}),
            ("eligibility", "2. Eligibility", {
                "en": "2. The student must be a girl enrolled in a school in Haryana and resident in Haryana.",
                "hi": "2. विद्यार्थी हरियाणा के किसी स्कूल में नामांकित छात्रा हो और हरियाणा की निवासी हो।",
                "pa": "2. ਵਿਦਿਆਰਥੀ ਹਰਿਆਣਾ ਦੇ ਕਿਸੇ ਸਕੂਲ ਵਿੱਚ ਦਾਖ਼ਲ ਵਿਦਿਆਰਥਣ ਹੋਵੇ ਅਤੇ ਹਰਿਆਣਾ ਦੀ ਵਸਨੀਕ ਹੋਵੇ।"}),
            ("documents", "3. Documents", {
                "en": "3. A school enrolment certificate is required.",
                "hi": "3. स्कूल नामांकन प्रमाण पत्र आवश्यक है।",
                "pa": "3. ਸਕੂਲ ਦਾਖ਼ਲਾ ਸਰਟੀਫਿਕੇਟ ਲੋੜੀਂਦਾ ਹੈ।"}),
            ("application", "4. Application", {
                "en": "4. The school forwards the list of eligible girl students to the district education office.",
                "hi": "4. स्कूल पात्र छात्राओं की सूची ज़िला शिक्षा कार्यालय को भेजता है।",
                "pa": "4. ਸਕੂਲ ਯੋਗ ਵਿਦਿਆਰਥਣਾਂ ਦੀ ਸੂਚੀ ਜ਼ਿਲ੍ਹਾ ਸਿੱਖਿਆ ਦਫ਼ਤਰ ਨੂੰ ਭੇਜਦਾ ਹੈ।"})]),
        [_rule(sid, "R1", "gender", "eq", "female", "G1", 2, {"en": "Student is a girl", "hi": "विद्यार्थी छात्रा है", "pa": "ਵਿਦਿਆਰਥੀ ਕੁੜੀ ਹੈ"}),
         _rule(sid, "R2", "is_student", "is_true", None, "G2", 2, {"en": "Currently enrolled", "hi": "वर्तमान में नामांकित", "pa": "ਇਸ ਵੇਲੇ ਦਾਖ਼ਲ"}),
         _rule(sid, "R3", "education_level", "eq", "school", "G3", 2, {"en": "Studying in school", "hi": "स्कूल में पढ़ रही है", "pa": "ਸਕੂਲ ਵਿੱਚ ਪੜ੍ਹ ਰਹੀ ਹੈ"}),
         _rule(sid, "R4", "state", "eq", "Haryana", "G4", 2, {"en": "Resides in Haryana", "hi": "हरियाणा की निवासी", "pa": "ਹਰਿਆਣਾ ਦੀ ਵਸਨੀਕ"})])

    from app.seed.telugu import apply as add_telugu  # machine-assisted Telugu, flagged as unreviewed
    add_telugu(schemes, clauses, rules)
    return schemes, clauses, rules
