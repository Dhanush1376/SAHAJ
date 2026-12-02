"""LLM-only eligibility BASELINE (paper Sec. VII comparison). Evaluation use only.

The production system never lets a language model decide eligibility; this script
exists to measure how an LLM that reads the clauses and the profile directly compares
with the deterministic three-valued engine on the same synthetic D2 profiles.

    BG_LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=... python -m app.evaluation.llm_baseline --n 40

It makes one API call per (profile, scheme) pair, which costs money — keep --n small.
Results are written to stdout; nothing is stored as authoritative.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict

PROMPT = """You are given the eligibility clauses of one welfare scheme and a citizen profile.
Decide whether the citizen meets the scheme's eligibility conditions.
Answer "T" if every condition is met, "F" if any condition is clearly not met,
"U" if information needed for a decision is missing or uncertain (confidence below {gamma}).
Return only JSON: {{"status": "T"|"F"|"U"}}

CLAUSES:
{clauses}

PROFILE (attribute: value, confidence):
{profile}
"""


def _ask(provider: str, text: str) -> str | None:
    from app.config import get_settings

    s = get_settings()
    if provider == "anthropic":
        import anthropic

        client = anthropic.Anthropic(api_key=s.anthropic_api_key or None)
        resp = client.beta.messages.create(model=s.anthropic_model, max_tokens=200, output_config={"effort": "low"},
                                           betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                           messages=[{"role": "user", "content": text}])
        if resp.stop_reason == "refusal":
            return None
        out = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    else:
        import httpx

        r = httpx.post(f"{s.openai_compatible_base_url.rstrip('/')}/chat/completions", timeout=120,
                       headers={"Authorization": f"Bearer {s.openai_compatible_api_key}"} if s.openai_compatible_api_key else {},
                       json={"model": s.openai_compatible_model, "temperature": 0, "messages": [{"role": "user", "content": text}]})
        r.raise_for_status()
        out = r.json()["choices"][0]["message"]["content"]
    m = re.search(r'"status"\s*:\s*"([TFU])"', out)
    return m.group(1) if m else None


def run(n: int, seed: int) -> dict:
    from app.config import get_settings
    from app.db.store import get_db
    from app.evaluation import metrics as M
    from app.evaluation.datasets import d2_profiles, oracle_outcome
    from app.main import startup

    s = get_settings()
    if s.llm_provider not in ("anthropic", "openai-compatible"):
        return {"status": "not_run", "reason": "set BG_LLM_PROVIDER to anthropic or openai-compatible"}
    startup()
    db = get_db()
    rules = defaultdict(list)
    for r in db.rules.find({"status": "approved"}, {"_id": 0}):
        rules[r["scheme_id"]].append(r)
    order = {"F": 0, "U": 1, "T": 2}
    pred, gold, failures = [], [], 0
    for prof in d2_profiles(n, seed):
        p = prof["profile"]
        for sid, rs in rules.items():
            groups = defaultdict(list)
            for r in rs:
                groups[r["group_id"]].append(order[oracle_outcome(r, p, s.gamma)])
            g = min((max(v) for v in groups.values()), default=1)
            clauses = "\n".join(f"- {c['text']}" for c in db.clauses.find({"scheme_id": sid, "language": "en", "kind": "eligibility"}, {"_id": 0, "text": 1}))
            prof_txt = "\n".join(f"{k}: {v.get('value')} ({v.get('confidence', 1.0)})" for k, v in p.items()) or "(empty)"
            ans = _ask(s.llm_provider, PROMPT.format(gamma=s.gamma, clauses=clauses, profile=prof_txt))
            if ans is None:
                failures += 1
                ans = "U"
            pred.append(ans)
            gold.append({0: "F", 1: "U", 2: "T"}[g])
    return {"suite": "llm_only_eligibility_baseline", "provider": s.llm_provider, "model": s.anthropic_model if s.llm_provider == "anthropic" else s.openai_compatible_model,
            "provenance": "synthetic D2 profiles; gold from independent oracle", "pairs": len(gold), "unparseable_or_refused": failures,
            "scheme_level_agreement": M.agreement(pred, gold), "insufficient_recall": M.insufficient_recall(pred, gold)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=3)
    a = ap.parse_args()
    json.dump(run(a.n, a.seed), sys.stdout, indent=2)
    print()
