"""Retrieval-grounded generation + post-hoc citation verification (Sec. V-B, Eq. 6).

The generator receives the query, its language, evidence E, scheme metadata, the
deterministic eligibility trace and the ranking. Output is a list of sentences:

  kind="fact"        factual claim; MUST cite clause IDs in E; checked by Eq. 6
  kind="eligibility" copied from the rule engine (template, never LLM-written);
                     verified by exact match against the engine status
  kind="notice"      non-factual (disclaimers, "evidence is insufficient", questions)

ok(a) = 1[ {} != C_a ⊆ E  and  max_{c in C_a} NLI(c, a) >= eta ]
Failed fact sentences are regenerated once (LLM providers) and otherwise dropped;
a dropped claim is replaced by an explicit "not available" notice. Citation
faithfulness CF = mean ok(a) over fact sentences.

Providers
- extractive: no LLM. Sentences are clause text itself (verbatim), so every claim
  is traceable by construction. Clearly labelled; default when no key is set.
- anthropic : Claude via the official SDK (model BG_ANTHROPIC_MODEL).
- openai-compatible: any OpenAI-style chat endpoint (e.g. a local Ollama server).
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.config import get_settings
from app.core.nli import get_nli

log = logging.getLogger(__name__)

T = {
    "intro": {"en": "Here is what the official clauses retrieved for your question say.",
              "hi": "आपके प्रश्न के लिए प्राप्त आधिकारिक धाराओं के अनुसार जानकारी नीचे है।",
              "pa": "ਤੁਹਾਡੇ ਸਵਾਲ ਲਈ ਮਿਲੀਆਂ ਅਧਿਕਾਰਤ ਧਾਰਾਵਾਂ ਅਨੁਸਾਰ ਜਾਣਕਾਰੀ ਹੇਠਾਂ ਹੈ।",
              "te": "మీ ప్రశ్నకు లభించిన అధికారిక నిబంధనల ప్రకారం సమాచారం క్రింద ఉంది."},
    "none": {"en": "I could not find official clauses that answer this question. I will not guess.",
             "hi": "मुझे इस प्रश्न का उत्तर देने वाली आधिकारिक धाराएँ नहीं मिलीं। मैं अनुमान नहीं लगाऊँगा।",
             "pa": "ਮੈਨੂੰ ਇਸ ਸਵਾਲ ਦਾ ਜਵਾਬ ਦੇਣ ਵਾਲੀਆਂ ਅਧਿਕਾਰਤ ਧਾਰਾਵਾਂ ਨਹੀਂ ਮਿਲੀਆਂ। ਮੈਂ ਅੰਦਾਜ਼ਾ ਨਹੀਂ ਲਗਾਵਾਂਗਾ।",
             "te": "ఈ ప్రశ్నకు సమాధానం ఇచ్చే అధికారిక నిబంధనలు నాకు దొరకలేదు. నేను ఊహించి చెప్పను."},
    "dropped": {"en": "One statement was removed because the cited clause did not support it.",
                "hi": "एक कथन हटाया गया क्योंकि उद्धृत धारा उसका समर्थन नहीं करती थी।",
                "pa": "ਇੱਕ ਕਥਨ ਹਟਾਇਆ ਗਿਆ ਕਿਉਂਕਿ ਹਵਾਲਾ ਦਿੱਤੀ ਧਾਰਾ ਉਸ ਦੀ ਪੁਸ਼ਟੀ ਨਹੀਂ ਕਰਦੀ ਸੀ।",
                "te": "ఉదహరించిన నిబంధన సమర్థించనందున ఒక వాక్యం తొలగించబడింది."},
    "T": {"en": "{name}: likely eligible — every encoded condition is met.",
          "hi": "{name}: संभवतः पात्र — सभी दर्ज शर्तें पूरी होती हैं।",
          "pa": "{name}: ਸੰਭਵ ਤੌਰ 'ਤੇ ਯੋਗ — ਸਾਰੀਆਂ ਦਰਜ ਸ਼ਰਤਾਂ ਪੂਰੀਆਂ ਹੁੰਦੀਆਂ ਹਨ।",
          "te": "{name}: బహుశా అర్హులు — నమోదు చేసిన అన్ని షరతులు నెరవేరాయి."},
    "F": {"en": "{name}: not eligible — at least one required condition is not met.",
          "hi": "{name}: पात्र नहीं — कम से कम एक आवश्यक शर्त पूरी नहीं होती।",
          "pa": "{name}: ਯੋਗ ਨਹੀਂ — ਘੱਟੋ-ਘੱਟ ਇੱਕ ਲੋੜੀਂਦੀ ਸ਼ਰਤ ਪੂਰੀ ਨਹੀਂ ਹੁੰਦੀ।",
          "te": "{name}: అర్హులు కారు — కనీసం ఒక అవసరమైన షరతు నెరవేరలేదు."},
    "U": {"en": "{name}: needs more information ({missing}).",
          "hi": "{name}: और जानकारी चाहिए ({missing})।",
          "pa": "{name}: ਹੋਰ ਜਾਣਕਾਰੀ ਚਾਹੀਦੀ ਹੈ ({missing})।",
          "te": "{name}: మరింత సమాచారం కావాలి ({missing})."},
    "advisory": {"en": "This is advisory guidance. The issuing authority makes the final decision.",
                 "hi": "यह केवल सलाह है। अंतिम निर्णय जारी करने वाला प्राधिकरण लेता है।",
                 "pa": "ਇਹ ਸਿਰਫ਼ ਸਲਾਹ ਹੈ। ਅੰਤਿਮ ਫ਼ੈਸਲਾ ਜਾਰੀ ਕਰਨ ਵਾਲੀ ਅਥਾਰਟੀ ਕਰਦੀ ਹੈ।",
                 "te": "ఇది సలహా మాత్రమే. తుది నిర్ణయం జారీ చేసే అధికారిదే."},
}

SYSTEM_PROMPT = """You write answers for BharatGov Intelligence, an advisory service on Indian government schemes.
Rules you must follow:
1. Use ONLY the clauses in EVIDENCE for any factual statement about a scheme. Never use outside knowledge.
2. Never invent conditions, benefit amounts, deadlines, URLs or document requirements.
3. Do NOT state or re-derive eligibility. Eligibility sentences are added separately from a rule engine.
4. Every factual sentence must list the clause_id values that support it in "citations".
5. If the evidence does not answer something, add a sentence of kind "notice" saying the information is not available.
6. Write in the language code given as ANSWER_LANGUAGE (en=English, hi=Hindi in Devanagari, pa=Punjabi in Gurmukhi, te=Telugu in Telugu script).
7. Use short, plain sentences that a citizen with little formal education can follow.
Return JSON: {"sentences": [{"text": str, "kind": "fact"|"notice", "citations": [clause_id, ...]}]}"""


@dataclass
class Sentence:
    text: str
    kind: str
    citations: list[str] = field(default_factory=list)
    scheme_id: str | None = None
    ok: bool | None = None
    nli_max: float | None = None
    reason: str | None = None


@dataclass
class GeneratedAnswer:
    language: str
    sentences: list[Sentence]
    provider: str
    nli_model: str
    eta: float
    citation_faithfulness: float | None
    dropped: list[dict]
    regenerated: int
    cited_sources: list[dict]


class Provider(Protocol):
    name: str
    def draft(self, query: str, lang: str, evidence: list[dict], context: dict) -> list[Sentence]: ...
    def redraft(self, sentence: Sentence, evidence: list[dict], lang: str) -> Sentence | None: ...


def _first_sentences(text: str, limit: int = 320) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = re.split(r"(?<=[.।])\s", text)
    out = ""
    for part in cut:
        if len(out) + len(part) > limit:
            break
        out = f"{out} {part}".strip()
    return out or text[:limit]


class ExtractiveProvider:
    """No-LLM provider: emits the evidence clauses themselves, ordered by relevance."""
    name = "extractive (no LLM; verbatim clause text)"

    def draft(self, query, lang, evidence, context):
        intent = context.get("intent", "find_schemes")
        kinds_pref = {"list_documents": ["documents", "application"], "understand_benefit": ["benefit"],
                      "explain_criteria": ["eligibility"], "check_eligibility": ["eligibility"]}.get(intent)
        ev = sorted(evidence, key=lambda e: (0 if not kinds_pref or e["kind"] in kinds_pref else 1, -e["similarity"]))
        return [Sentence(text=_first_sentences(e["text"]), kind="fact", citations=[e["clause_id"]],
                         scheme_id=e["scheme_id"]) for e in ev[:6]]

    def redraft(self, sentence, evidence, lang):
        return None


class AnthropicProvider:
    def __init__(self):
        import anthropic

        s = get_settings()
        self.client = anthropic.Anthropic(api_key=s.anthropic_api_key or None)
        self.model = s.anthropic_model
        self.name = f"anthropic:{self.model}"

    def _call(self, user: str) -> list[dict]:
        resp = self.client.beta.messages.create(
            model=self.model, max_tokens=4000, system=SYSTEM_PROMPT,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            messages=[{"role": "user", "content": user}])
        if resp.stop_reason == "refusal":
            return []
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        return _parse_json_sentences(text)

    def draft(self, query, lang, evidence, context):
        payload = {"ANSWER_LANGUAGE": lang, "QUESTION": query, "INTENT": context.get("intent"),
                   "EVIDENCE": [{"clause_id": e["clause_id"], "scheme": e["scheme_id"], "text": e["text"]} for e in evidence],
                   "SCHEMES": context.get("schemes", {})}
        return [Sentence(text=r.get("text", ""), kind=r.get("kind", "fact"), citations=list(r.get("citations", [])))
                for r in self._call(json.dumps(payload, ensure_ascii=False))]

    def redraft(self, sentence, evidence, lang):
        payload = {"ANSWER_LANGUAGE": lang, "TASK": "Rewrite this sentence so that it is fully supported by the cited "
                   "clauses, or return an empty list if impossible.", "SENTENCE": sentence.text,
                   "EVIDENCE": [{"clause_id": e["clause_id"], "text": e["text"]} for e in evidence]}
        rows = self._call(json.dumps(payload, ensure_ascii=False))
        return Sentence(text=rows[0]["text"], kind="fact", citations=list(rows[0].get("citations", []))) if rows else None


class OpenAICompatibleProvider(AnthropicProvider):
    def __init__(self):
        s = get_settings()
        self.base, self.model = s.openai_compatible_base_url.rstrip("/"), s.openai_compatible_model
        self.key = s.openai_compatible_api_key
        self.name = f"openai-compatible:{self.model}"

    def _call(self, user: str) -> list[dict]:
        import httpx

        r = httpx.post(f"{self.base}/chat/completions", timeout=120,
                       headers={"Authorization": f"Bearer {self.key}"} if self.key else {},
                       json={"model": self.model, "temperature": 0, "response_format": {"type": "json_object"},
                             "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return _parse_json_sentences(r.json()["choices"][0]["message"]["content"])


def _parse_json_sentences(text: str) -> list[dict]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    return [r for r in data.get("sentences", []) if isinstance(r, dict) and r.get("text")]


def get_provider() -> Provider:
    p = get_settings().llm_provider
    if p == "anthropic":
        return AnthropicProvider()
    if p == "openai-compatible":
        return OpenAICompatibleProvider()
    return ExtractiveProvider()


def verify_sentence(sent: Sentence, evidence_by_id: dict[str, dict], eta: float) -> Sentence:
    """Eq. 6."""
    if not sent.citations:
        sent.ok, sent.reason = False, "no citation"
        return sent
    if not set(sent.citations) <= set(evidence_by_id):
        sent.ok, sent.reason = False, "citation outside evidence set E"
        return sent
    nli = get_nli()
    sent.nli_max = max(nli.entailment(evidence_by_id[c]["text"], sent.text) for c in sent.citations)
    sent.ok = sent.nli_max >= eta
    sent.reason = None if sent.ok else f"NLI {sent.nli_max:.2f} < eta {eta}"
    return sent


def generate_answer(query: str, lang: str, evidence: list[dict], context: dict,
                    eligibility: list[dict], scheme_names: dict[str, str]) -> GeneratedAnswer:
    s = get_settings()
    lang = lang if lang in ("en", "hi", "pa", "te") else "en"
    provider = get_provider()
    ev_by_id = {e["clause_id"]: e for e in evidence}
    out: list[Sentence] = []
    dropped: list[dict] = []
    regenerated = 0

    if not evidence:
        out.append(Sentence(T["none"][lang], "notice"))
    else:
        out.append(Sentence(T["intro"][lang], "notice"))
        try:
            drafts = provider.draft(query, lang, evidence, context)
        except Exception as e:  # provider failure is reported, never papered over
            log.exception("generation provider failed")
            drafts = []
            out.append(Sentence(f"[generation unavailable: {type(e).__name__}]", "notice"))
        for d in drafts:
            if d.kind == "notice":
                d.citations = []
                out.append(d)
                continue
            d.kind = "fact"
            verify_sentence(d, ev_by_id, s.eta)
            if not d.ok and s.regenerate_failed_sentences:
                try:
                    r = provider.redraft(d, evidence, lang)
                except Exception:
                    r = None
                if r is not None:
                    regenerated += 1
                    verify_sentence(r, ev_by_id, s.eta)
                    if r.ok:
                        out.append(r)
                        continue
            if d.ok:
                if d.scheme_id is None and d.citations:
                    d.scheme_id = ev_by_id[d.citations[0]]["scheme_id"]
                out.append(d)
            else:
                dropped.append({"text": d.text, "citations": d.citations, "reason": d.reason, "nli_max": d.nli_max})
        if dropped:
            out.append(Sentence(T["dropped"][lang] if len(dropped) == 1 else
                                f"{T['dropped'][lang]} (×{len(dropped)})", "notice"))

    # Eligibility statements: copied verbatim from the deterministic engine.
    for er in eligibility:
        name = scheme_names.get(er["scheme_id"], er["scheme_id"])
        st = er["status"]
        txt = T[st][lang].format(name=name, missing=", ".join(er.get("missing_labels") or er["missing_attributes"]))
        clauses = list(dict.fromkeys(t["clause_id"] for t in er["trace"]))
        out.append(Sentence(txt, "eligibility", clauses, er["scheme_id"], ok=True, reason="engine output"))
    out.append(Sentence(T["advisory"][lang], "notice"))

    facts = [x for x in out if x.kind == "fact"]
    n_fact = len(facts) + len(dropped)
    cf = (len(facts) / n_fact) if n_fact else None
    cited = {}
    for x in out:
        if x.kind == "fact":
            for c in x.citations:
                e = ev_by_id[c]
                cited[c] = {"clause_id": c, "scheme_id": e["scheme_id"], "source_title": e["source_title"],
                            "source_url": e["source_url"], "section": e.get("source_section")}
    return GeneratedAnswer(language=lang, sentences=out, provider=provider.name, nli_model=get_nli().name,
                           eta=s.eta, citation_faithfulness=cf, dropped=dropped, regenerated=regenerated,
                           cited_sources=list(cited.values()))
