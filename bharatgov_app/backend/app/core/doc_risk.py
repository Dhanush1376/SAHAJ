"""Algorithm 4, lines 4-14: rule cross-validation, signals, bounded risk, routing.

Signals s_k in [0, 1] (three families, Sec. V-E):
  consistency : stated_vs_certified_mismatch (Eq. 17), rule_violation,
                out_of_validity_window, identifier_check_failed
  visual      : visual_layout_irregularity (font/size/baseline of value tokens
                vs. the rest of the document), visual_compression_inconsistency
                (error-level analysis of value regions vs. other text regions)
  extraction  : low_field_confidence, missing_mandatory_fields

rho = sum_k w_k s_k,  contrib_k = w_k s_k / max(rho, eps0)          (Eq. 18)
review = 1[rho >= theta  or  exists k in K: s_k = 1]                (Eq. 19)

These are review-triage signals. They do NOT establish forgery or fraud, and no
citizen is rejected automatically. Inapplicable signals (e.g. ELA on a born-digital
PDF) are set to 0 and flagged `applicable: false`; weights are not renormalised.
"""
from __future__ import annotations

from datetime import date, timedelta
from statistics import median
from typing import Any

import numpy as np

from app.config import get_settings
from app.core.documents import DOC_SPECS, OCRResult, PATTERNS, age_from_dob
from app.core.eligibility import K, evaluate_rule
from app.models.schemas import Rule

DISCLAIMER = ("Document consistency signals are intended to assist review. They do not establish forgery or "
              "fraud. A human reviewer and the issuing authority retain the decision.")
EPS0 = 1e-9
KEY_FIELDS = ("annual_income", "certificate_number", "name", "issue_date", "valid_until", "category",
              "disability_percent", "date_of_birth")


def relative_deviation(stated: float, certified: float, nu: float) -> float:
    """Eq. 17: delta = |a - a_hat| / max(|a_hat|, nu)."""
    return abs(stated - certified) / max(abs(certified), nu)


def confirmed_attributes(fields: dict[str, dict], today: date | None = None) -> dict[str, dict]:
    """Map confirmed document fields to profile attributes (value + confidence)."""
    out: dict[str, dict] = {}
    for f in fields.values():
        attr, val = f.get("attribute"), f.get("value")
        if not attr or val is None:
            continue
        if attr == "age":
            val = age_from_dob(val, today)
        out[attr] = {"value": val, "confidence": float(f.get("confidence", 0.0)),
                     "source": "document_confirmed", "edited": bool(f.get("edited"))}
    return out


# ---------------------------------------------------------------- visual signals
def _layout_irregularity(fields: dict[str, dict], ocr: OCRResult) -> tuple[float, list[dict], bool]:
    key = [f for n, f in fields.items() if n in KEY_FIELDS and f.get("boxes")]
    if len(key) < 2:
        return 0.0, [], False
    findings: list[dict] = []
    if ocr.path == "text_layer":
        fonts = [tuple(fs) for f in key for fs in f.get("fonts", [])]
        if not fonts:
            return 0.0, [], False
        modal = max(set(fonts), key=fonts.count)
        for f in key:
            for font, size in f.get("fonts", []):
                if font != modal[0] or (modal[1] and abs(size - modal[1]) / modal[1] > 0.15):
                    findings.append({"field": f["field"], "issue": "font differs from other field values",
                                     "observed": [font, size], "typical": list(modal)})
                    break
    else:
        heights = {f["field"]: median([b[3] - b[1] for b in f["boxes"]]) for f in key}
        typical = median(heights.values())
        for f in key:
            h = heights[f["field"]]
            if typical and abs(h / typical - 1) > 0.25:
                findings.append({"field": f["field"], "issue": "text height differs from other values",
                                 "observed": round(h, 1), "typical": round(typical, 1)})
                continue
            if f.get("label_boxes"):
                vb = median([b[3] for b in f["boxes"]])
                lb = median([b[3] for b in f["label_boxes"]])
                if abs(vb - lb) > 0.35 * max(h, 1):
                    findings.append({"field": f["field"], "issue": "value baseline misaligned with its label",
                                     "observed": round(vb - lb, 1)})
    return min(1.0, len(findings) / max(1, len(key)) * 2), findings, True


def _ela_inconsistency(fields: dict[str, dict], ocr: OCRResult, mime: str) -> tuple[float, list[dict], bool]:
    if ocr.path == "text_layer" or not ocr.raw_images or mime == "application/pdf":
        return 0.0, [], False
    import cv2

    raw = ocr.raw_images[0]
    ok, enc = cv2.imencode(".jpg", raw, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        return 0.0, [], False
    ela = cv2.absdiff(raw, cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE)).astype(np.float32)
    region = {}
    for f in fields.values():
        vals = []
        for x0, y0, x1, y1 in f.get("boxes", []):
            patch = ela[max(int(y0), 0):int(y1) + 1, max(int(x0), 0):int(x1) + 1]
            if patch.size:
                vals.append(float(patch.mean()))
        if vals:
            region[f["field"]] = float(np.mean(vals))
    if len(region) < 3:
        return 0.0, [], False
    med = median(region.values()) or 1e-3
    findings = [{"field": k, "issue": "compression error level differs from other text regions",
                 "ratio": round(v / med, 2)} for k, v in region.items() if v / med > 2.0]
    worst = max(region.values()) / med
    return float(min(1.0, max(0.0, (worst - 2.0) / 3.0))), findings, True


# ---------------------------------------------------------------- main
def assess(*, fields: dict[str, dict], doc_type: str | None, rules: list[Rule], stated: dict[str, Any],
           ocr: OCRResult | None, mime: str, today: date | None = None) -> dict:
    s = get_settings()
    today = today or date.today()
    spec = DOC_SPECS.get(doc_type or "", {"mandatory": ["name", "certificate_number", "issuing_authority"],
                                         "validity_days": None})
    signals: dict[str, dict] = {}
    certified = confirmed_attributes(fields, today)

    # -- consistency: stated vs certified (Eq. 17) and rule checks with the SAME rule objects
    mismatches, rule_checks = [], []
    for attr, cv in certified.items():
        st = stated.get(attr)
        st_val = st.get("value") if isinstance(st, dict) else st
        if st_val is None or (isinstance(st, dict) and st.get("source") == "document_confirmed"):
            continue
        if isinstance(cv["value"], (int, float)) and isinstance(st_val, (int, float)):
            eps = next((r.epsilon for r in rules if r.attribute == attr and r.epsilon is not None), s.epsilon_default)
            d = relative_deviation(float(st_val), float(cv["value"]), s.nu)
            mismatches.append({"attribute": attr, "stated": st_val, "certified": cv["value"], "delta": round(d, 4),
                               "epsilon": eps, "mismatch": d > eps})
        else:
            mismatches.append({"attribute": attr, "stated": st_val, "certified": cv["value"],
                               "mismatch": str(st_val).strip().lower() != str(cv["value"]).strip().lower()})
    for r in rules:
        if r.attribute in certified:
            t, val, conf = evaluate_rule(r, certified, s.gamma)
            rule_checks.append({"rule_id": r.rule_id, "attribute": r.attribute, "operator": str(r.operator),
                                "comparison_value": r.value, "value_used": val, "confidence": conf, "outcome": t.name,
                                "clause_id": r.clause_id, "source_url": r.source_url, "rule_version": r.version})
    signals["stated_vs_certified_mismatch"] = {
        "value": 1.0 if any(m["mismatch"] for m in mismatches) else 0.0, "applicable": bool(mismatches),
        "family": "consistency", "detail": mismatches}
    signals["rule_violation"] = {
        "value": 1.0 if any(c["outcome"] == K.F.name for c in rule_checks) else 0.0, "applicable": bool(rule_checks),
        "family": "consistency", "detail": [c for c in rule_checks if c["outcome"] == "F"]}

    # -- validity window
    issue = fields.get("issue_date", {}).get("value")
    valid_until = fields.get("valid_until", {}).get("value")
    window_issue, applicable = None, bool(issue or valid_until)
    if valid_until and date.fromisoformat(valid_until) < today:
        window_issue = f"validity ended on {valid_until}"
    elif issue and date.fromisoformat(issue) > today:
        window_issue = f"issue date {issue} is in the future"
    elif issue and not valid_until and spec.get("validity_days") and \
            date.fromisoformat(issue) + timedelta(days=spec["validity_days"]) < today:
        window_issue = f"issued {issue}; older than the {spec['validity_days']}-day validity assumed for this type"
    signals["out_of_validity_window"] = {"value": 1.0 if window_issue else 0.0, "applicable": applicable,
                                         "family": "consistency", "detail": window_issue}

    # -- identifier pattern
    cert = fields.get("certificate_number", {})
    raw = cert.get("raw") or ""
    signals["identifier_check_failed"] = {
        "value": 1.0 if raw and not PATTERNS["certificate_number"](raw) else 0.0, "applicable": bool(raw),
        "family": "consistency", "detail": None if not raw else ("pattern ok" if PATTERNS["certificate_number"](raw)
                                                                 else f"'{raw}' does not match the expected identifier pattern")}

    # -- visual
    lay, lay_f, lay_app = _layout_irregularity(fields, ocr) if ocr else (0.0, [], False)
    ela, ela_f, ela_app = _ela_inconsistency(fields, ocr, mime) if ocr else (0.0, [], False)
    signals["visual_layout_irregularity"] = {"value": round(lay, 4), "applicable": lay_app, "family": "visual", "detail": lay_f}
    signals["visual_compression_inconsistency"] = {"value": round(ela, 4), "applicable": ela_app, "family": "visual",
                                                   "detail": ela_f}

    # -- extraction quality
    mand = spec["mandatory"]
    missing = [m for m in mand if m not in fields or fields[m].get("value") is None]
    low = [m for m in mand if m in fields and fields[m].get("value") is not None and fields[m]["confidence"] < s.gamma]
    signals["low_field_confidence"] = {"value": round(len(low) / len(mand), 4), "applicable": True,
                                       "family": "extraction_quality", "detail": low}
    signals["missing_mandatory_fields"] = {"value": round(len(missing) / len(mand), 4), "applicable": True,
                                           "family": "extraction_quality", "detail": missing}

    # -- Eq. 18 / 15
    w = s.risk_weights
    rho = float(sum(w[k] * signals[k]["value"] for k in w))
    rho = min(1.0, max(0.0, rho))
    for k in w:
        signals[k]["weight"] = w[k]
        signals[k]["contribution"] = round(w[k] * signals[k]["value"] / max(rho, EPS0), 4) if rho > 0 else 0.0
    critical = [k for k in s.critical_signals if signals.get(k, {}).get("value") == 1.0]
    review = rho >= s.theta or bool(critical)
    return {"doc_type": doc_type, "signals": signals, "risk": round(rho, 4), "theta": s.theta,
            "critical_triggered": critical, "route_to_review": review, "rule_checks": rule_checks,
            "certified_attributes": certified, "disclaimer": DISCLAIMER,
            "risk_band": "review_recommended" if review else "no_review_triggered"}
