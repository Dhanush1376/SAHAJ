"""Scheme ingestion (Sec. V-B "Indexing").

parse (PDF / HTML / JSON) -> N_sigma -> clause segmentation at numbered paragraphs,
list items and headings -> metadata -> embeddings -> index (status "draft") ->
candidate rules (status "proposed", linked to their clause) -> expert review ->
publish. Machine-proposed rules are NEVER authoritative until approved, following
Kennan et al. as cited in the paper.

The rule proposer here is a transparent pattern matcher (age thresholds, income
ceilings, residence, gender, occupation). It proposes; it never approves.
"""
from __future__ import annotations

import json
import re
import uuid
from urllib.parse import urlparse

from fastapi import HTTPException

from app.core import audit
from app.core.attributes import STATES
from app.core.normalise import identify_script, normalise
from app.core.query_understanding import extract_income
from app.db.store import get_db
from app.services import repo

OFFICIAL_SUFFIXES = (".gov.in", ".nic.in")
_ENUM = re.compile(r"^\s*((\d+(\.\d+)*[.)])|(\([a-zivx]+\))|([a-z][.)])|[•\-–*])\s+", re.I)


def is_official(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host.endswith(OFFICIAL_SUFFIXES) or host in ("gov.in", "nic.in")


def fetch_official(url: str) -> tuple[bytes, str]:
    """Server-side fetch restricted to https official government domains (SSRF guard)."""
    import httpx

    u = urlparse(url)
    if u.scheme != "https" or not is_official(url):
        raise HTTPException(400, "Only https URLs on official government domains (.gov.in, .nic.in) can be fetched")
    r = httpx.get(url, timeout=30, follow_redirects=False)
    r.raise_for_status()
    if len(r.content) > 20 * 1024 * 1024:
        raise HTTPException(413, "Source too large")
    return r.content, r.headers.get("content-type", "")


def parse_pdf(data: bytes) -> list[dict]:
    import fitz

    blocks = []
    for pno, page in enumerate(fitz.open(stream=data, filetype="pdf"), 1):
        for b in page.get_text("blocks"):
            txt = " ".join(b[4].split())
            if txt:
                blocks.append({"text": txt, "page": pno, "heading": False})
    return blocks


def parse_html(data: bytes) -> list[dict]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(data, "lxml")
    for t in soup(["script", "style", "nav", "footer", "header"]):
        t.decompose()
    out = []
    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "td"]):
        txt = " ".join(el.get_text(" ").split())
        if txt:
            out.append({"text": txt, "page": None, "heading": el.name.startswith("h")})
    return out


def segment(blocks: list[dict], max_chars: int = 900) -> list[dict]:
    """Clause units: numbered/list items start a clause; headings become the section;
    long blocks are split at sentence ends (। or .) without crossing clause starts."""
    clauses, section = [], None
    for b in blocks:
        if b["heading"] or (len(b["text"]) < 70 and not _ENUM.match(b["text"]) and not b["text"].endswith((".", "।"))):
            section = b["text"][:120]
            continue
        parts = re.split(r"(?<=[.।])\s+(?=(?:\d+(?:\.\d+)*[.)]|\([a-zivx]+\)|[•\-–])\s)", b["text"])
        for p in parts:
            while len(p) > max_chars:
                cut = max(p.rfind(". ", 0, max_chars), p.rfind("। ", 0, max_chars))
                cut = cut + 1 if cut > 100 else max_chars
                clauses.append({"text": p[:cut].strip(), "section": section, "page": b["page"]})
                p = p[cut:]
            if len(p.strip()) >= 15:
                clauses.append({"text": p.strip(), "section": section, "page": b["page"]})
    return clauses


def classify_kind(text: str) -> str:
    t = normalise(text)
    if re.search(r"eligib|must be|should be|applicant|age|income|resident|पात्र|आयु|आय|निवासी|ਯੋਗ|ਉਮਰ|ਆਮਦਨ|ਵਸਨੀਕ", t):
        return "eligibility"
    if re.search(r"document|certificate|proof|दस्तावेज|प्रमाण|ਦਸਤਾਵੇਜ|ਸਰਟੀਫਿਕੇਟ|ਸਬੂਤ", t):
        return "documents"
    if re.search(r"benefit|assistance of|₹|rs\.?\s?\d|amount|लाभ|राशि|ਲਾਭ|ਰਕਮ", t):
        return "benefit"
    if re.search(r"apply|application|register|आवेदन|पंजीकरण|ਅਰਜ਼ੀ|ਅਰਜੀ|ਰਜਿਸਟਰ", t):
        return "application"
    return "general"


def propose_rules(scheme_id: str, clause: dict) -> list[dict]:
    t = normalise(clause["text"])
    props: list[tuple[str, str, object, str]] = []
    if (m := re.search(r"(?:at least|minimum age of|not less than|aged|above)\s*(\d{1,3})\s*years|(\d{1,3})\s*(?:years|वर्ष|साल|ਸਾਲ)\s*(?:or more|or above|या अधिक|से अधिक|ਜਾਂ ਵੱਧ)", t)):
        props.append(("age", "gte", int(m.group(1) or m.group(2)), "minimum age"))
    if (m := re.search(r"(?:below|less than|not more than|up to|upto|maximum age of)\s*(\d{1,3})\s*years", t)):
        props.append(("age", "lte", int(m.group(1)), "maximum age"))
    if re.search(r"income|आय|ਆਮਦਨ", t) and re.search(r"not exceed|exceeding|less than|below|up to|upto|से अधिक न|से कम|ਤੋਂ ਵੱਧ ਨਾ|ਤੋਂ ਘੱਟ", t):
        inc = extract_income(t)
        if inc:
            props.append(("annual_income", "lte", inc, "income ceiling"))
    for st in STATES:
        if re.search(rf"(resident|domicile|निवासी|ਵਸਨੀਕ)[^.।]{{0,40}}{re.escape(st.lower())}|{re.escape(st.lower())}[^.।]{{0,20}}(resident|domicile)", t):
            props.append(("state", "eq", st, "residence"))
            break
    if re.search(r"\b(women|woman|female|girls?)\b|महिला|छात्रा|ਔਰਤ|ਵਿਦਿਆਰਥਣ", t):
        props.append(("gender", "eq", "female", "gender restriction"))
    if re.search(r"\bfarmers?\b|किसान|ਕਿਸਾਨ", t):
        props.append(("occupation", "eq", "farmer", "occupation"))
    if re.search(r"\bstudents?\b|विद्यार्थी|ਵਿਦਿਆਰਥੀ", t):
        props.append(("is_student", "is_true", None, "student status"))
    out = []
    for i, (attr, op, val, why) in enumerate(props, 1):
        rid = f"{scheme_id}-P{uuid.uuid4().hex[:6]}"
        out.append({"rule_id": rid, "scheme_id": scheme_id, "attribute": attr, "operator": op, "value": val,
                    "group_id": f"{scheme_id}-PG-{attr}", "clause_id": clause["clause_id"], "source_url": clause["source_url"],
                    "version": 1, "status": "proposed", "description": {"en": f"Proposed ({why}) from clause text"},
                    "document_field": attr in ("age", "annual_income", "category", "disability_percent"),
                    "proposed_by": "pattern-proposer", "proposed_at": repo.now(), "evidence_excerpt": clause["text"][:300]})
    return out


def ingest(*, scheme_meta: dict, data: bytes | None, fmt: str, source_url: str, source_title: str,
           published: str | None, user_id: str) -> dict:
    db = get_db()
    sid = scheme_meta["scheme_id"]
    official = is_official(source_url)
    existing = repo.get_scheme(sid)
    if fmt == "json":
        rec = json.loads(data or b"{}")
        blocks = [{"text": c["text"], "page": c.get("page"), "heading": False, "section": c.get("section")}
                  for c in rec.get("clauses", [])]
        scheme_meta = {**rec.get("scheme", {}), **scheme_meta}
    elif fmt == "pdf":
        blocks = parse_pdf(data or b"")
    elif fmt == "html":
        blocks = parse_html(data or b"")
    else:
        raise HTTPException(400, "format must be pdf, html or json")
    segs = segment(blocks) if fmt != "json" else [{"text": b["text"], "section": b.get("section"), "page": b.get("page")} for b in blocks]
    if not segs:
        raise HTTPException(422, "No clauses could be segmented from the source")
    src_version = 1 + db.sources.count_documents({"scheme_id": sid})
    if not existing:
        db.schemes.insert_one({
            "scheme_id": sid, "name": scheme_meta.get("name") or {"en": sid}, "alt_names": scheme_meta.get("alt_names", []),
            "description": scheme_meta.get("description") or {"en": ""}, "level": scheme_meta.get("level", "central"),
            "department": scheme_meta.get("department", ""), "states": scheme_meta.get("states", ["ALL"]),
            "category": scheme_meta.get("category", "general"), "benefit_type": scheme_meta.get("benefit_type", "cash_transfer"),
            "benefit_description": scheme_meta.get("benefit_description") or {"en": ""}, "application_url": scheme_meta.get("application_url"),
            "official_source_url": source_url, "source_documents": [], "source_published": published,
            "last_verified": None, "status": "draft", "version": 1, "required_documents": scheme_meta.get("required_documents", []),
            "application_process": scheme_meta.get("application_process", {}), "target_group": scheme_meta.get("target_group", {}),
            "notes": {}, "languages": [], "synthetic": False, "schema_version": "1.0"})
    sch = repo.get_scheme(sid)
    clauses, proposals, langs = [], [], set()
    for i, sg in enumerate(segs, 1):
        lang = identify_script(sg["text"]).language.value
        langs.add(lang)
        c = {"clause_id": f"{sid}-S{src_version}-{i:03d}", "scheme_id": sid, "text": sg["text"], "language": lang,
             "kind": classify_kind(sg["text"]), "source_title": source_title, "source_url": source_url,
             "source_section": sg.get("section"), "source_page": sg.get("page"), "source_published": published,
             "source_version": src_version, "verified_at": None, "parallel_group": None, "state": sch["states"],
             "level": sch["level"], "category": sch["category"], "status": "draft"}
        clauses.append(c)
        if c["kind"] == "eligibility":
            proposals.extend(propose_rules(sid, c))
    repo.index_clauses(clauses)
    for p in proposals:
        db.rules.insert_one(dict(p))
    db.sources.insert_one({"source_id": uuid.uuid4().hex, "scheme_id": sid, "url": source_url, "title": source_title,
                           "version": src_version, "published": published, "official": official, "synthetic": False,
                           "ingested_at": repo.now(), "ingested_by": user_id, "status": "pending_verification",
                           "clause_count": len(clauses)})
    db.schemes.update_one({"scheme_id": sid}, {"$push": {"source_documents": {"title": source_title, "url": source_url,
                                                                             "version": src_version}},
                                              "$addToSet": {"languages": {"$each": sorted(langs)}}})
    job = {"job_id": uuid.uuid4().hex, "scheme_id": sid, "format": fmt, "source_url": source_url, "official_domain": official,
           "clauses": len(clauses), "proposed_rules": len(proposals), "ts": repo.now(), "by": user_id,
           "warnings": [] if official else ["Source is not on an official government domain; it must not be treated as authoritative."]}
    db.ingestion_jobs.insert_one(dict(job))
    audit.record("ingestion", action=fmt, user_id=user_id, scheme_id=sid, source_versions={source_url: src_version},
                 metadata={"clauses": len(clauses), "proposed_rules": len(proposals), "official": official})
    return job


def review_rule(rule_id: str, version: int, decision: str, reviewer_id: str, note: str | None,
                edits: dict | None = None) -> dict:
    """Approve/reject a proposed rule. An edit creates a new version (old one superseded)."""
    from app.models.schemas import Rule

    db = get_db()
    r = db.rules.find_one({"rule_id": rule_id, "version": version}, {"_id": 0})
    if not r:
        raise HTTPException(404, "Rule not found")
    if decision not in ("approve", "reject"):
        raise HTTPException(422, "decision must be approve or reject")
    if edits:
        new = {**r, **{k: v for k, v in edits.items() if k in ("attribute", "operator", "value", "group_id", "description",
                                                              "confidence_threshold", "epsilon", "document_field")}}
        new["version"] = 1 + max(x["version"] for x in db.rules.find({"rule_id": rule_id}, {"version": 1}))
        Rule(**new)  # schema validation
        db.rules.update_many({"rule_id": rule_id, "status": "approved"}, {"$set": {"status": "superseded"}})
        r = new
        db.rules.insert_one(dict(r))
    else:
        Rule(**r)
    status = "approved" if decision == "approve" else "rejected"
    if status == "approved":
        db.rules.update_many({"rule_id": rule_id, "status": "approved", "version": {"$ne": r["version"]}},
                             {"$set": {"status": "superseded"}})
    db.rules.update_one({"rule_id": rule_id, "version": r["version"]},
                        {"$set": {"status": status, "reviewed_by": reviewer_id, "reviewed_at": repo.now(), "review_note": note}})
    audit.record("rule_review", action=status, user_id=reviewer_id, scheme_id=r["scheme_id"],
                 rule_versions={rule_id: r["version"]}, metadata={"note": note, "edited": bool(edits)})
    if status == "approved":
        audit.record("rule_published", action=f"{rule_id} v{r['version']}", user_id=reviewer_id, scheme_id=r["scheme_id"],
                     rule_versions={rule_id: r["version"]})
    return db.rules.find_one({"rule_id": rule_id, "version": r["version"]}, {"_id": 0})


def verify_scheme(scheme_id: str, user_id: str, activate: bool) -> dict:
    """Record a source verification (sets last_verified) and optionally activate the scheme."""
    db = get_db()
    sch = repo.get_scheme(scheme_id)
    if not sch:
        raise HTTPException(404, "Scheme not found")
    today = repo.today().isoformat()
    upd = {"last_verified": today}
    if activate:
        if not repo.approved_rules(scheme_id):
            raise HTTPException(409, "A scheme cannot be activated without at least one approved rule")
        upd["status"] = "active"
        db.clauses.update_many({"scheme_id": scheme_id}, {"$set": {"status": "active", "verified_at": today}})
    else:
        db.clauses.update_many({"scheme_id": scheme_id}, {"$set": {"verified_at": today}})
    db.schemes.update_one({"scheme_id": scheme_id}, {"$set": upd})
    db.sources.update_many({"scheme_id": scheme_id}, {"$set": {"last_verified": today, "status": "verified"}})
    audit.record("source_verification", action="activated" if activate else "verified", user_id=user_id, scheme_id=scheme_id,
                 metadata={"last_verified": today})
    return repo.get_scheme(scheme_id)
