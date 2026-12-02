"""Dataset D4: SYNTHETIC certificates with field-level truth and seeded inconsistencies.

Every generated file carries the visible text "SYNTHETIC TEST DOCUMENT - NOT A REAL
CERTIFICATE" and uses invented names and authorities. Real certificates may only be
added with explicit written consent (Sec. VII), never by this generator.
"""
from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np

WATERMARK = "SYNTHETIC TEST DOCUMENT - NOT A REAL CERTIFICATE"
NAMES = ["Gurpreet Kaur", "Harjit Singh", "Sunita Devi", "Amandeep Sandhu", "Rekha Sharma", "Baldev Raj", "Simran Gill"]
DISTRICTS = ["Ludhiana", "Jalandhar", "Patiala", "Bathinda", "Amritsar"]
VARIANTS = ["correct", "rule_violation", "expired", "bad_identifier", "missing_field", "tampered_font",
            "poor_scan", "tampered_image"]


@dataclass
class SynthCert:
    doc_id: str
    variant: str
    fields: dict
    seeded_inconsistency: bool
    expected_signals: list[str]
    file: str
    mime: str
    stated_income: float | None = None
    notes: list[str] = field(default_factory=list)


def _fields(rng: random.Random, today: date) -> dict:
    issue = today - timedelta(days=rng.randint(20, 200))
    return {"certificate_number": f"PB/{issue.year}/{rng.randint(100000, 999999)}", "name": rng.choice(NAMES),
            "district": rng.choice(DISTRICTS), "state": "Punjab",
            "annual_income": rng.choice([60000, 95000, 120000, 150000, 180000, 195000]),
            "financial_year": f"{issue.year - 1}-{str(issue.year)[2:]}", "issue_date": issue.strftime("%d/%m/%Y"),
            "valid_until": (issue + timedelta(days=364)).strftime("%d/%m/%Y"),
            "issuing_authority": "Tehsildar, Demo Tehsil Office (synthetic)"}


def _fmt_inr(v: float) -> str:
    s = str(int(v))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def render_pdf(f: dict, path: Path, tamper_income_font: bool = False) -> None:
    import fitz

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((150, 70), "GOVERNMENT OF DEMO STATE (SYNTHETIC)", fontsize=13, fontname="hebo")
    page.insert_text((200, 100), "INCOME CERTIFICATE", fontsize=16, fontname="hebo")
    page.insert_text((90, 125), WATERMARK, fontsize=10, fontname="helv", color=(0.8, 0, 0))
    rows = [("Certificate No:", f.get("certificate_number")), ("Name:", f.get("name")), ("District:", f.get("district")),
            ("State:", f.get("state")),
            ("Annual Family Income:", f"Rs. {_fmt_inr(f['annual_income'])}/-" if f.get("annual_income") is not None else None),
            ("Financial Year:", f.get("financial_year")), ("Date of Issue:", f.get("issue_date")),
            ("Valid Until:", f.get("valid_until")), ("Issuing Authority:", f.get("issuing_authority"))]
    y = 180
    for label, value in rows:
        if value is None:
            continue
        page.insert_text((70, y), label, fontsize=12, fontname="helv")
        if tamper_income_font and label.startswith("Annual"):
            page.insert_text((250, y + 2), value, fontsize=14.5, fontname="cour")
        else:
            page.insert_text((250, y), value, fontsize=12, fontname="helv")
        y += 34
    page.insert_text((70, y + 40), "This certificate is generated for software testing only.", fontsize=9, fontname="helv")
    doc.save(str(path))


def rasterise(pdf_path: Path, png_path: Path, *, degrade: bool, rng: random.Random, dpi: int = 150, jpeg: bool = False) -> None:
    import cv2
    import fitz

    pix = fitz.open(str(pdf_path))[0].get_pixmap(dpi=dpi)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR if pix.n == 3 else cv2.COLOR_RGBA2BGR)
    if degrade:
        h, w = img.shape[:2]
        M = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(1.5, 3.0), 1.0)
        img = cv2.warpAffine(img, M, (w, h), borderValue=(255, 255, 255))
        img = cv2.GaussianBlur(img, (3, 3), 0.8)
        noise = np.random.default_rng(rng.randint(0, 10**6)).normal(0, 9, img.shape)
        img = np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    if jpeg:
        cv2.imwrite(str(png_path), img, [cv2.IMWRITE_JPEG_QUALITY, 55 if degrade else 85])
    else:
        cv2.imwrite(str(png_path), img)


def tamper_image(jpg_path: Path, rng: random.Random) -> None:
    """Re-render the income value region from a differently compressed source (seeded alteration)."""
    import cv2

    img = cv2.imread(str(jpg_path))
    h, w = img.shape[:2]
    # income row is the 5th row: y = 180 + 4*34 = 316 pt -> pixels at 150 dpi
    s = 150 / 72
    y0, y1, x0, x1 = int((316 - 14) * s), int((316 + 6) * s), int(245 * s), int(450 * s)
    patch = np.full((y1 - y0, x1 - x0, 3), 255, np.uint8)
    cv2.putText(patch, "Rs. 1,20,000/-", (8, int(0.75 * (y1 - y0))), cv2.FONT_HERSHEY_SIMPLEX, 0.95, (0, 0, 0), 2, cv2.LINE_AA)
    ok, enc = cv2.imencode(".png", patch)
    img[y0:y1, x0:x1] = cv2.imdecode(enc, cv2.IMREAD_COLOR)
    cv2.imwrite(str(jpg_path), img, [cv2.IMWRITE_JPEG_QUALITY, 92])


def generate(out_dir: Path, n_per_variant: int = 2, seed: int = 11, today: date | None = None) -> list[SynthCert]:
    rng = random.Random(seed)
    today = today or date.today()
    out_dir.mkdir(parents=True, exist_ok=True)
    certs: list[SynthCert] = []
    for variant in VARIANTS:
        for i in range(n_per_variant):
            f = _fields(rng, today)
            did = f"D4-{variant}-{i}"
            expected, notes = [], []
            tamper_font = False
            if variant == "rule_violation":
                f["annual_income"] = rng.choice([240000, 260000])
                expected = ["rule_violation"]
            elif variant == "expired":
                old = today - timedelta(days=500)
                f.update(issue_date=old.strftime("%d/%m/%Y"), valid_until=(old + timedelta(days=364)).strftime("%d/%m/%Y"))
                expected = ["out_of_validity_window"]
            elif variant == "bad_identifier":
                f["certificate_number"] = f"{rng.randint(1000, 99999)}"
                expected = ["identifier_check_failed"]
            elif variant == "missing_field":
                f["certificate_number"] = None
                expected = ["missing_mandatory_fields"]
            elif variant == "tampered_font":
                tamper_font = True
                expected = ["visual_layout_irregularity"]
            pdf = out_dir / f"{did}.pdf"
            render_pdf(f, pdf, tamper_income_font=tamper_font)
            file, mime = pdf, "application/pdf"
            if variant == "poor_scan":
                file, mime = out_dir / f"{did}.jpg", "image/jpeg"
                rasterise(pdf, file, degrade=True, rng=rng, jpeg=True)
                notes.append("degraded raster: rotation, blur, noise, JPEG q55")
                expected = []
            elif variant == "tampered_image":
                file, mime = out_dir / f"{did}.jpg", "image/jpeg"
                rasterise(pdf, file, degrade=False, rng=rng, jpeg=True)
                tamper_image(file, rng)
                f["annual_income"] = 120000  # what the altered pixels now show
                expected = ["visual_compression_inconsistency"]
                notes.append("income region re-rendered with a different source and compression")
            if file != pdf:
                pdf.unlink(missing_ok=True)
            truth = {k: v for k, v in f.items() if v is not None}
            certs.append(SynthCert(did, variant, truth, bool(expected), expected, file.name, mime,
                                   stated_income=truth.get("annual_income"), notes=notes))
    (out_dir / "manifest.json").write_text(json.dumps([asdict(c) for c in certs], indent=1, default=str), encoding="utf-8")
    return certs
