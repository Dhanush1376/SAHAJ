"""Typed citizen attribute schema (Sec. V-A).

Only attributes that some approved rule or ranking feature needs are ever asked
for. Sensitive attributes (category, disability, gender) are requested only when
a published rule of a candidate scheme references them.
"""
from __future__ import annotations

from typing import Any

from app.models.schemas import AttributeDef, AttributeType

STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
          "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
          "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
          "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Delhi", "Jammu and Kashmir", "Ladakh",
          "Chandigarh", "Puducherry"]

OCCUPATIONS = ["farmer", "student", "labourer", "self_employed", "salaried", "unemployed", "homemaker", "artisan", "other"]


def _d(name, typ, en, hi, pa, qen, qhi, qpa, **kw) -> AttributeDef:
    return AttributeDef(name=name, type=typ, label={"en": en, "hi": hi, "pa": pa},
                        question={"en": qen, "hi": qhi, "pa": qpa}, **kw)


ATTRIBUTES: dict[str, AttributeDef] = {a.name: a for a in [
    _d("age", AttributeType.integer, "Age", "आयु", "ਉਮਰ", "How old are you (in years)?", "आपकी आयु कितने वर्ष है?",
       "ਤੁਹਾਡੀ ਉਮਰ ਕਿੰਨੇ ਸਾਲ ਹੈ?", unit="years"),
    _d("gender", AttributeType.enum, "Gender", "लिंग", "ਲਿੰਗ", "What is your gender?", "आपका लिंग क्या है?",
       "ਤੁਹਾਡਾ ਲਿੰਗ ਕੀ ਹੈ?", enum_values=["female", "male", "transgender"], sensitive=True),
    _d("state", AttributeType.enum, "State of residence", "निवास राज्य", "ਰਿਹਾਇਸ਼ੀ ਰਾਜ", "Which state do you live in?",
       "आप किस राज्य में रहते हैं?", "ਤੁਸੀਂ ਕਿਸ ਰਾਜ ਵਿੱਚ ਰਹਿੰਦੇ ਹੋ?", enum_values=STATES),
    _d("district", AttributeType.string, "District", "ज़िला", "ਜ਼ਿਲ੍ਹਾ", "Which district do you live in?",
       "आप किस ज़िले में रहते हैं?", "ਤੁਸੀਂ ਕਿਸ ਜ਼ਿਲ੍ਹੇ ਵਿੱਚ ਰਹਿੰਦੇ ਹੋ?"),
    _d("occupation", AttributeType.enum, "Occupation", "व्यवसाय", "ਕਿੱਤਾ", "What is your main occupation?",
       "आपका मुख्य व्यवसाय क्या है?", "ਤੁਹਾਡਾ ਮੁੱਖ ਕਿੱਤਾ ਕੀ ਹੈ?", enum_values=OCCUPATIONS),
    _d("annual_income", AttributeType.number, "Annual family income (₹)", "वार्षिक पारिवारिक आय (₹)",
       "ਸਾਲਾਨਾ ਪਰਿਵਾਰਕ ਆਮਦਨ (₹)", "What is your family's total annual income in rupees?",
       "आपके परिवार की कुल वार्षिक आय कितने रुपये है?", "ਤੁਹਾਡੇ ਪਰਿਵਾਰ ਦੀ ਕੁੱਲ ਸਾਲਾਨਾ ਆਮਦਨ ਕਿੰਨੇ ਰੁਪਏ ਹੈ?", unit="INR"),
    _d("category", AttributeType.enum, "Social category", "सामाजिक वर्ग", "ਸਮਾਜਿਕ ਵਰਗ",
       "Which social category is on your certificate (General, OBC, SC, ST, EWS)?",
       "आपके प्रमाणपत्र पर कौन सा वर्ग है (सामान्य, ओबीसी, एससी, एसटी, ईडब्ल्यूएस)?",
       "ਤੁਹਾਡੇ ਸਰਟੀਫਿਕੇਟ ਉੱਤੇ ਕਿਹੜਾ ਵਰਗ ਹੈ (ਜਨਰਲ, ਓਬੀਸੀ, ਐਸਸੀ, ਐਸਟੀ, ਈਡਬਲਯੂਐਸ)?",
       enum_values=["general", "obc", "sc", "st", "ews"], sensitive=True),
    _d("disability", AttributeType.boolean, "Has a certified disability", "प्रमाणित दिव्यांगता", "ਪ੍ਰਮਾਣਿਤ ਅਪੰਗਤਾ",
       "Do you have a certified disability?", "क्या आपके पास प्रमाणित दिव्यांगता है?", "ਕੀ ਤੁਹਾਡੇ ਕੋਲ ਪ੍ਰਮਾਣਿਤ ਅਪੰਗਤਾ ਹੈ?",
       sensitive=True),
    _d("disability_percent", AttributeType.number, "Disability percentage", "दिव्यांगता प्रतिशत", "ਅਪੰਗਤਾ ਪ੍ਰਤੀਸ਼ਤ",
       "What disability percentage is on your certificate?", "आपके प्रमाणपत्र पर दिव्यांगता प्रतिशत कितना है?",
       "ਤੁਹਾਡੇ ਸਰਟੀਫਿਕੇਟ ਉੱਤੇ ਅਪੰਗਤਾ ਪ੍ਰਤੀਸ਼ਤ ਕਿੰਨੀ ਹੈ?", sensitive=True, unit="%"),
    _d("is_student", AttributeType.boolean, "Currently a student", "वर्तमान में विद्यार्थी", "ਇਸ ਵੇਲੇ ਵਿਦਿਆਰਥੀ",
       "Are you currently enrolled as a student?", "क्या आप अभी विद्यार्थी के रूप में नामांकित हैं?",
       "ਕੀ ਤੁਸੀਂ ਇਸ ਵੇਲੇ ਵਿਦਿਆਰਥੀ ਵਜੋਂ ਦਾਖ਼ਲ ਹੋ?"),
    _d("education_level", AttributeType.enum, "Course level", "पाठ्यक्रम स्तर", "ਕੋਰਸ ਪੱਧਰ",
       "Which level are you studying at?", "आप किस स्तर पर पढ़ रहे हैं?", "ਤੁਸੀਂ ਕਿਸ ਪੱਧਰ 'ਤੇ ਪੜ੍ਹ ਰਹੇ ਹੋ?",
       enum_values=["school", "post_matric", "undergraduate", "postgraduate", "vocational"]),
    _d("receives_govt_pension", AttributeType.boolean, "Already receives a government pension",
       "पहले से सरकारी पेंशन मिलती है", "ਪਹਿਲਾਂ ਹੀ ਸਰਕਾਰੀ ਪੈਨਸ਼ਨ ਮਿਲਦੀ ਹੈ", "Do you already receive any government pension?",
       "क्या आपको पहले से कोई सरकारी पेंशन मिलती है?", "ਕੀ ਤੁਹਾਨੂੰ ਪਹਿਲਾਂ ਹੀ ਕੋਈ ਸਰਕਾਰੀ ਪੈਨਸ਼ਨ ਮਿਲਦੀ ਹੈ?"),
    _d("land_holding_acres", AttributeType.number, "Cultivable land owned (acres)", "स्वामित्व वाली कृषि भूमि (एकड़)",
       "ਮਾਲਕੀ ਵਾਲੀ ਵਾਹੀਯੋਗ ਜ਼ਮੀਨ (ਏਕੜ)", "How many acres of cultivable land does your family own?",
       "आपके परिवार के पास कितने एकड़ कृषि भूमि है?", "ਤੁਹਾਡੇ ਪਰਿਵਾਰ ਕੋਲ ਕਿੰਨੇ ਏਕੜ ਵਾਹੀਯੋਗ ਜ਼ਮੀਨ ਹੈ?", unit="acres"),
    _d("marital_status", AttributeType.enum, "Marital status", "वैवाहिक स्थिति", "ਵਿਆਹੁਤਾ ਸਥਿਤੀ",
       "What is your marital status?", "आपकी वैवाहिक स्थिति क्या है?", "ਤੁਹਾਡੀ ਵਿਆਹੁਤਾ ਸਥਿਤੀ ਕੀ ਹੈ?",
       enum_values=["unmarried", "married", "widowed", "divorced"], sensitive=True),
    _d("has_bank_account", AttributeType.boolean, "Has a bank account in own name", "अपने नाम पर बैंक खाता",
       "ਆਪਣੇ ਨਾਮ 'ਤੇ ਬੈਂਕ ਖਾਤਾ", "Do you have a bank account in your own name?", "क्या आपके नाम पर बैंक खाता है?",
       "ਕੀ ਤੁਹਾਡੇ ਨਾਮ 'ਤੇ ਬੈਂਕ ਖਾਤਾ ਹੈ?"),
    _d("family_size", AttributeType.integer, "Family members", "परिवार के सदस्य", "ਪਰਿਵਾਰਕ ਮੈਂਬਰ",
       "How many members are in your family?", "आपके परिवार में कितने सदस्य हैं?", "ਤੁਹਾਡੇ ਪਰਿਵਾਰ ਵਿੱਚ ਕਿੰਨੇ ਮੈਂਬਰ ਹਨ?"),
]}


def coerce(name: str, value: Any) -> Any:
    """Validate and convert a value to the attribute's declared type. Raises ValueError."""
    if name not in ATTRIBUTES:
        raise ValueError(f"unknown attribute {name}")
    a = ATTRIBUTES[name]
    if value is None:
        raise ValueError("value required")
    if a.type == AttributeType.integer:
        v = int(float(str(value).replace(",", "")))
        if name == "age" and not 0 <= v <= 120:
            raise ValueError("age out of range")
        if v < 0:
            raise ValueError("must be non-negative")
        return v
    if a.type == AttributeType.number:
        v = float(str(value).replace(",", ""))
        if v < 0:
            raise ValueError("must be non-negative")
        return v
    if a.type == AttributeType.boolean:
        if isinstance(value, bool):
            return value
        s = str(value).strip().lower()
        if s in {"true", "yes", "1"}:
            return True
        if s in {"false", "no", "0"}:
            return False
        raise ValueError("expected yes/no")
    if a.type == AttributeType.enum:
        s = str(value).strip()
        for ev in a.enum_values or []:
            if s.lower() == ev.lower():
                return ev
        raise ValueError(f"expected one of {a.enum_values}")
    return str(value).strip()[:120]
