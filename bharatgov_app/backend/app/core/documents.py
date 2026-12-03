"""Document processing for Algorithm 4, lines 1-3 (Sec. V-E, Eq. 16).

Preprocess(D): born-digital PDF -> PyMuPDF text layer (no OCR); otherwise raster
  (PDF pages at 200 dpi or the uploaded image) -> OpenCV clean-up: grayscale,
  denoise, CLAHE contrast, deskew, binarisation; plus image-quality metrics.
OCR(I): PaddleOCR (PP-OCRv5) or Tesseract; tokens with boxes and confidences p_t.
ExtractFields(O): label-value layout cues on reconstructed lines, typed patterns,
  c_f = 1_pat(f) * (prod_t p_t)^(1/|T_f|)   (Eq. 16)

Nothing produced here is a verified fact: fields stay "unconfirmed" until the
citizen confirms or corrects them.
"""
from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import lru_cache
from typing import Any

import numpy as np

from app.config import get_settings
from app.core.normalise import normalise

log = logging.getLogger(__name__)


@dataclass
class Token:
    text: str
    conf: float
    box: tuple[float, float, float, float]  # x0, y0, x1, y1 (page pixels / points)
    page: int = 0
    font: str | None = None
    size: float | None = None


@dataclass
class OCRResult:
    tokens: list[Token]
    engine: str
    path: str  # "text_layer" | "ocr"
    quality: dict = field(default_factory=dict)
    images: list[Any] = field(default_factory=list)  # cleaned grayscale pages (for visual signals)
    raw_images: list[Any] = field(default_factory=list)


# ---------------------------------------------------------------- preprocessing
def image_quality(gray: np.ndarray) -> dict:
    import cv2

    return {"blur_laplacian_var": float(cv2.Laplacian(gray, cv2.CV_64F).var()),
            "contrast_std": float(gray.std()), "height": int(gray.shape[0]), "width": int(gray.shape[1])}


def deskew_angle(binary_inv: np.ndarray) -> float:
    import cv2

    pts = cv2.findNonZero(binary_inv)
    if pts is None or len(pts) < 50:
        return 0.0
    angle = cv2.minAreaRect(pts)[-1]
    if angle > 45:
        angle -= 90
    return float(angle) if abs(angle) <= 15 else 0.0


def clean_image(img: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
    """Returns (cleaned grayscale for OCR, binarised, info)."""
    import cv2

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    q = image_quality(gray)
    den = cv2.fastNlMeansDenoising(gray, h=10)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(den)
    _, inv = cv2.threshold(clahe, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ang = deskew_angle(inv)
    if abs(ang) > 0.3:
        h, w = clahe.shape
        M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
        clahe = cv2.warpAffine(clahe, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    binar = cv2.adaptiveThreshold(clahe, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    q.update(deskew_degrees=round(ang, 2), low_resolution=q["height"] < 700, blurry=q["blur_laplacian_var"] < 60,
             low_contrast=q["contrast_std"] < 30)
    return clahe, binar, q


def _bgr(clean: np.ndarray) -> np.ndarray:
    import cv2

    return cv2.cvtColor(clean, cv2.COLOR_GRAY2BGR)


# ---------------------------------------------------------------- OCR engines
class OCRUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=4)
def _paddle(lang: str):
    from paddleocr import PaddleOCR

    # enable_mkldnn=False: PaddlePaddle 3.x oneDNN kernels raise NotImplementedError
    # (ConvertPirAttribute2RuntimeAttribute) on some Windows CPUs; plain CPU kernels are slower but work.
    return PaddleOCR(lang=lang, use_doc_orientation_classify=False, use_doc_unwarping=False,
                     use_textline_orientation=False, enable_mkldnn=False)


PADDLE_LANG = {"en": "en", "hi": "hi", "pa": None, "te": "te"}  # PaddleOCR has no Gurmukhi recogniser
TESS_LANG = {"en": "eng", "hi": "hin+eng", "pa": "pan+eng", "te": "tel+eng"}


def paddle_ocr(img: np.ndarray, lang: str, page: int = 0) -> list[Token]:
    plang = PADDLE_LANG.get(lang)
    if plang is None:
        raise OCRUnavailable(f"PaddleOCR has no model for '{lang}'")
    try:
        ocr = _paddle(plang)
    except Exception as e:
        raise OCRUnavailable(f"PaddleOCR unavailable: {e}") from e
    res = ocr.predict(img)
    toks: list[Token] = []
    for r in res or []:
        data = r.json.get("res", r.json) if hasattr(r, "json") else r
        texts, scores = data.get("rec_texts", []), data.get("rec_scores", [])
        polys = data.get("rec_polys", data.get("dt_polys", []))
        for t, sc, poly in zip(texts, scores, polys):
            arr = np.asarray(poly, dtype=float)
            x0, y0, x1, y1 = arr[:, 0].min(), arr[:, 1].min(), arr[:, 0].max(), arr[:, 1].max()
            words = t.split()
            if not words:
                continue
            # PP-OCR scores lines; words inherit the line score, boxes split by character share.
            total = sum(len(w) for w in words) + len(words) - 1
            cx = x0
            for w in words:
                wx = (x1 - x0) * len(w) / max(total, 1)
                toks.append(Token(w, float(sc), (cx, y0, cx + wx, y1), page))
                cx += wx + (x1 - x0) / max(total, 1)
    return toks


def tesseract_ocr(img: np.ndarray, lang: str, page: int = 0) -> list[Token]:
    try:
        import pytesseract
    except ImportError as e:
        raise OCRUnavailable("pytesseract not installed") from e
    try:
        d = pytesseract.image_to_data(img, lang=TESS_LANG.get(lang, "eng"), output_type=pytesseract.Output.DICT)
    except Exception as e:
        raise OCRUnavailable(f"Tesseract unavailable: {e}") from e
    toks = []
    for i, w in enumerate(d["text"]):
        c = float(d["conf"][i])
        if w.strip() and c >= 0:
            x, y, ww, hh = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
            toks.append(Token(w, c / 100.0, (x, y, x + ww, y + hh), page))
    return toks


def run_ocr(img: np.ndarray, lang: str, page: int) -> tuple[list[Token], str]:
    eng = get_settings().ocr_engine
    order = {"paddleocr": [paddle_ocr], "tesseract": [tesseract_ocr], "auto": [paddle_ocr, tesseract_ocr]}[eng]
    errors = []
    for fn in order:
        try:
            return fn(img, lang, page), fn.__name__.replace("_ocr", "")
        except OCRUnavailable as e:
            errors.append(str(e))
    raise OCRUnavailable("; ".join(errors))


# ---------------------------------------------------------------- Preprocess + OCR
def process_file(data: bytes, mime: str, lang: str = "en") -> OCRResult:
    import cv2
    import fitz

    s = get_settings()
    if mime == "application/pdf":
        doc = fitz.open(stream=data, filetype="pdf")
        toks: list[Token] = []
        chars = 0
        for pno, page in enumerate(doc):
            for blk in page.get_text("dict")["blocks"]:
                for line in blk.get("lines", []):
                    for span in line.get("spans", []):
                        x0, y0 = span["bbox"][0], span["bbox"][1]
                        words = span["text"].split()
                        total = max(sum(len(w) for w in words) + len(words) - 1, 1)
                        width = span["bbox"][2] - span["bbox"][0]
                        cx = x0
                        for w in words:
                            wx = width * len(w) / total
                            toks.append(Token(w, s.text_layer_token_confidence, (cx, y0, cx + wx, span["bbox"][3]),
                                              pno, span.get("font"), round(float(span.get("size", 0)), 2)))
                            cx += wx + width / total
                            chars += len(w)
        if chars >= s.min_text_layer_chars:
            imgs = []
            for page in doc:  # rasterise anyway for visual signals (not for reading text)
                pix = page.get_pixmap(dpi=100)
                arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                imgs.append(cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY if pix.n == 3 else cv2.COLOR_RGBA2GRAY))
            return OCRResult(toks, "pymupdf-text-layer", "text_layer", {"pages": len(doc)}, imgs, imgs)
        raws = []
        for page in doc:
            pix = page.get_pixmap(dpi=200)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            raws.append(cv2.cvtColor(arr, cv2.COLOR_RGB2BGR if pix.n == 3 else cv2.COLOR_RGBA2BGR))
    else:
        img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Unreadable image")
        raws = [img]
    toks, cleaned, qual, engine = [], [], {}, ""
    for pno, raw in enumerate(raws):
        clean, _binar, q = clean_image(raw)
        cleaned.append(clean)
        qual[f"page_{pno}"] = q
        t, engine = run_ocr(_bgr(clean), lang, pno)
        toks.extend(t)
    return OCRResult(toks, engine, "ocr", qual, cleaned, [r if r.ndim == 2 else cv2.cvtColor(r, cv2.COLOR_BGR2GRAY) for r in raws])


# ---------------------------------------------------------------- field extraction
DOC_SPECS: dict[str, dict] = {
    "income_certificate": {
        "title": [r"income certificate", r"आय प्रमाण", r"ਆਮਦਨ ਸਰਟੀਫਿਕੇਟ", r"ਆਮਦਨ ਪ੍ਰਮਾਣ"],
        "mandatory": ["name", "annual_income", "certificate_number", "issuing_authority", "issue_date"],
        "validity_days": 365},
    "category_certificate": {
        "title": [r"caste certificate", r"category certificate", r"जाति प्रमाण", r"ਜਾਤੀ ਸਰਟੀਫਿਕੇਟ"],
        "mandatory": ["name", "category", "certificate_number", "issuing_authority", "issue_date"],
        "validity_days": None},
    "disability_certificate": {
        "title": [r"disability certificate", r"दिव्यांगता प्रमाण", r"ਅਪੰਗਤਾ ਸਰਟੀਫਿਕੇਟ"],
        "mandatory": ["name", "disability_percent", "certificate_number", "issuing_authority", "issue_date"],
        "validity_days": None},
    "age_proof": {"title": [r"birth certificate", r"date of birth certificate", r"जन्म प्रमाण", r"ਜਨਮ ਸਰਟੀਫਿਕੇਟ"],
                  "mandatory": ["name", "date_of_birth", "certificate_number", "issuing_authority"], "validity_days": None},
}

LABELS: dict[str, list[str]] = {
    "name": ["applicant name", "name of applicant", "name", "नाम", "ਨਾਮ"],
    "annual_income": ["annual family income", "annual income", "total income", "income", "वार्षिक आय", "आय", "ਸਾਲਾਨਾ ਆਮਦਨ", "ਆਮਦਨ"],
    "financial_year": ["financial year", "for the year", "year", "वित्तीय वर्ष", "ਵਿੱਤੀ ਸਾਲ"],
    "issuing_authority": ["issuing authority", "issued by", "जारीकर्ता प्राधिकारी", "ਜਾਰੀ ਕਰਨ ਵਾਲੀ ਅਥਾਰਟੀ"],
    "certificate_number": ["certificate number", "certificate no", "cert no", "प्रमाणपत्र संख्या", "ਸਰਟੀਫਿਕੇਟ ਨੰਬਰ"],
    "issue_date": ["date of issue", "issue date", "issued on", "जारी करने की तिथि", "ਜਾਰੀ ਕਰਨ ਦੀ ਮਿਤੀ"],
    "valid_until": ["valid until", "valid upto", "valid up to", "valid till", "वैधता", "ਵੈਧਤਾ"],
    "date_of_birth": ["date of birth", "dob", "जन्म तिथि", "ਜਨਮ ਮਿਤੀ"],
    "category": ["category", "caste category", "वर्ग", "ਵਰਗ"],
    "disability_percent": ["percentage of disability", "disability percentage", "दिव्यांगता प्रतिशत", "ਅਪੰਗਤਾ ਪ੍ਰਤੀਸ਼ਤ"],
    "state": ["state", "राज्य", "ਰਾਜ"],
    "district": ["district", "ज़िला", "जिला", "ਜ਼ਿਲ੍ਹਾ"],
}
FIELD_TO_ATTRIBUTE = {"annual_income": "annual_income", "category": "category", "disability_percent": "disability_percent",
                      "state": "state", "district": "district", "date_of_birth": "age"}

_DATE_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d %B %Y", "%d %b %Y")


def parse_date(s: str) -> date | None:
    s = s.strip().rstrip(".,")
    for f in _DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def parse_amount(s: str) -> float | None:
    t = normalise(s).replace("₹", " ").replace("rs.", " ").replace("rs", " ").replace("inr", " ").replace("/-", " ")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(lakh|lac|लाख|ਲੱਖ)?", t)
    if not m:
        return None
    v = float(m.group(1))
    return v * 100000 if m.group(2) else v


PATTERNS: dict[str, Any] = {
    "name": lambda v: bool(re.fullmatch(r"[^\d:/]{2,80}", v.strip())) and len(v.split()) <= 6,
    "annual_income": lambda v: parse_amount(v) is not None,
    "financial_year": lambda v: bool(re.fullmatch(r"(19|20)\d{2}(\s*[-–/]\s*(19|20)?\d{2})?", v.strip())),
    "issuing_authority": lambda v: len(v.strip()) >= 4 and not re.fullmatch(r"[\d\W]+", v.strip()),
    "certificate_number": lambda v: bool(re.fullmatch(r"[A-Z]{2,6}[/-]\d{2,4}[/-]\d{3,10}", v.strip().upper())),
    "issue_date": lambda v: parse_date(v) is not None,
    "valid_until": lambda v: parse_date(v) is not None,
    "date_of_birth": lambda v: parse_date(v) is not None,
    "category": lambda v: normalise(v) in {"general", "obc", "sc", "st", "ews", "सामान्य", "ओबीसी", "अनुसूचित जाति",
                                          "अनुसूचित जनजाति"},
    "disability_percent": lambda v: bool(re.fullmatch(r"\d{1,3}(\.\d+)?\s*%?", v.strip())) and float(re.sub(r"[^\d.]", "", v)) <= 100,
    "state": lambda v: len(v.strip()) >= 3,
    "district": lambda v: len(v.strip()) >= 3,
}


def typed_value(fname: str, raw: str) -> Any:
    raw = raw.strip()
    if fname == "annual_income":
        return parse_amount(raw)
    if fname in ("issue_date", "valid_until", "date_of_birth"):
        d = parse_date(raw)
        return d.isoformat() if d else None
    if fname == "disability_percent":
        return float(re.sub(r"[^\d.]", "", raw) or "nan")
    if fname == "category":
        n = normalise(raw)
        return {"सामान्य": "general", "ओबीसी": "obc", "अनुसूचित जाति": "sc", "अनुसूचित जनजाति": "st"}.get(n, n)
    if fname == "certificate_number":
        return raw.upper()
    return raw


def group_lines(tokens: list[Token]) -> list[list[Token]]:
    """Reconstruct reading-order lines from token boxes (y-centre clustering)."""
    toks = sorted(tokens, key=lambda t: (t.page, (t.box[1] + t.box[3]) / 2, t.box[0]))
    lines: list[list[Token]] = []
    for t in toks:
        yc, h = (t.box[1] + t.box[3]) / 2, max(t.box[3] - t.box[1], 1)
        if lines:
            last = lines[-1]
            lyc = sum((x.box[1] + x.box[3]) / 2 for x in last) / len(last)
            if last[0].page == t.page and abs(yc - lyc) < 0.5 * h:
                last.append(t)
                continue
        lines.append([t])
    return [sorted(l, key=lambda t: t.box[0]) for l in lines]


def field_confidence(fname: str, raw: str, tokens: list[Token]) -> tuple[float, bool, float]:
    """Eq. 16. Returns (c_f, pattern_ok, geometric_mean)."""
    pat = PATTERNS.get(fname, lambda v: bool(v.strip()))(raw) if raw else False
    if not tokens:
        return 0.0, bool(pat), 0.0
    gm = math.exp(sum(math.log(max(t.conf, 1e-6)) for t in tokens) / len(tokens))
    return (gm if pat else 0.0), bool(pat), gm


def detect_doc_type(text: str) -> str | None:
    n = normalise(text)
    for dt, spec in DOC_SPECS.items():
        if any(re.search(p, n) for p in spec["title"]):
            return dt
    return None


def _strip_colon(t: Token) -> Token:
    return Token(t.text.strip(":"), t.conf, t.box, t.page, t.font, t.size)


def _label_spans(texts: list[str], label_index: list[tuple[list[str], str]]) -> list[tuple[int, int, str]]:
    """Non-overlapping label occurrences in a line (longest labels win), left to right."""
    taken = [False] * len(texts)
    spans = []
    for lt, fname in label_index:
        for start in range(len(texts) - len(lt) + 1):
            end = start + len(lt)
            if any(taken[start:end]):
                continue
            if [x.strip(":") for x in texts[start:end]] == lt:
                # a label must be followed by ':' (on its last token or the next) or end the line
                nxt = texts[end] if end < len(texts) else ""
                if texts[end - 1].endswith(":") or nxt.startswith(":") or end == len(texts):
                    spans.append((start, end, fname))
                    for i in range(start, end):
                        taken[i] = True
    return sorted(spans)


def extract_fields(ocr: OCRResult) -> dict:
    """Label-value extraction. A label is matched only when followed by ':' or at line end;
    the value runs to the next label on the same line (or is the next line). Among several
    candidates for a field, the first that passes its type pattern wins."""
    lines = group_lines(ocr.tokens)
    full = " ".join(t.text for l in lines for t in l)
    doc_type = detect_doc_type(full)
    label_index = sorted(((normalise(lbl).split(), f) for f, lbls in LABELS.items() for lbl in lbls), key=lambda x: -len(x[0]))
    candidates: dict[str, list[dict]] = {}
    for li, line in enumerate(lines):
        texts = [normalise(t.text) for t in line]
        spans = _label_spans(texts, label_index)
        for si, (start, end, fname) in enumerate(spans):
            stop = spans[si + 1][0] if si + 1 < len(spans) else len(line)
            value_toks = [_strip_colon(t) for t in line[end:stop]]
            value_toks = [t for t in value_toks if t.text]
            if not value_toks and stop == len(line) and li + 1 < len(lines):
                nxt = lines[li + 1]
                if not _label_spans([normalise(t.text) for t in nxt], label_index):
                    value_toks = nxt
            raw = " ".join(t.text for t in value_toks).strip(" :")
            cf, pat, gm = field_confidence(fname, raw, value_toks)
            candidates.setdefault(fname, []).append({
                "field": fname, "raw": raw, "value": typed_value(fname, raw) if pat else None, "confidence": round(cf, 4),
                "pattern_ok": pat, "ocr_geo_mean": round(gm, 4), "attribute": FIELD_TO_ATTRIBUTE.get(fname),
                "boxes": [list(map(float, t.box)) for t in value_toks],
                "label_boxes": [list(map(float, t.box)) for t in line[start:end]],
                "page": value_toks[0].page if value_toks else line[start].page,
                "fonts": [[t.font, t.size] for t in value_toks if t.font],
                "token_confidences": [round(t.conf, 4) for t in value_toks]})
    found = {f: next((c for c in cs if c["pattern_ok"]), cs[0]) for f, cs in candidates.items()}
    return {"doc_type": doc_type, "fields": found, "line_count": len(lines), "token_count": len(ocr.tokens)}


def age_from_dob(dob_iso: str, on: date | None = None) -> int:
    d = date.fromisoformat(dob_iso)
    on = on or date.today()
    return on.year - d.year - ((on.month, on.day) < (d.month, d.day))
