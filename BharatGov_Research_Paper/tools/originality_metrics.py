"""Local originality and style metrics for main.tex.

This is NOT Turnitin, iThenticate or any commercial detector. It measures:
  1. Verbatim overlap with the source report (the authors' original .docx):
     the share of the paper's word 8-grams (and 5-grams) that also occur in the report,
     plus the longest shared run of words.
  2. Internal repetition: share of 6-grams that occur more than once in the paper.
  3. Style indicators often associated with machine-generated prose:
     rate of stock "LLM-favoured" words/phrases per 1000 words, sentence-length
     variation (coefficient of variation; human prose usually varies more), and
     the share of sentences that open with a connective adverb.

Usage: python tools/originality_metrics.py main.tex "path/to/source_report.docx" [label]
"""
import re
import statistics
import sys
from pathlib import Path

STOCK = [
    "delve", "leverage", "leverages", "leveraging", "crucial", "pivotal", "seamless", "seamlessly",
    "robust", "holistic", "comprehensive", "furthermore", "moreover", "additionally", "notably",
    "in conclusion", "it is worth noting", "plays a vital role", "plays a crucial role",
    "in today's", "ever-evolving", "landscape", "paradigm", "cutting-edge", "state-of-the-art",
    "harness", "empower", "empowers", "streamline", "underscores", "showcase", "realm",
    "tapestry", "multifaceted", "intricate", "foster", "fostering", "endeavor", "endeavour",
    "a testament to", "navigate", "navigating", "unlock", "bridging the gap", "game-changer",
    "transformative", "meticulous", "meticulously", "commendable", "embark", "elevate",
    "in summary", "overall,", "ultimately", "significantly", "effectively", "efficiently",
]
CONNECTIVE_OPENERS = ("furthermore", "moreover", "additionally", "however", "therefore", "thus",
                      "consequently", "in addition", "notably", "importantly", "overall", "finally")


def detex(src: str) -> str:
    src = re.sub(r"(?<!\\)%.*", "", src)
    src = src.split(r"\begin{document}", 1)[-1].split(r"\bibliographystyle", 1)[0]
    for env in ("equation", "align", "algorithm", "verbatim", "tabular", "figure\\*?", "split"):
        src = re.sub(r"\\begin\{%s\}.*?\\end\{%s\}" % (env, env), " ", src, flags=re.S)
    src = re.sub(r"\\input\{[^}]*\}", " ", src)
    src = src.replace("\\$", "")
    src = re.sub(r"\$[^$]*\$", " X ", src)
    src = re.sub(r"\\(cite|ref|eqref|label|url)\{[^}]*\}", " ", src)
    src = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", src)
    src = re.sub(r"[{}~\\]", " ", src)
    return re.sub(r"\s+", " ", src).strip()


def docx_text(path: str) -> str:
    import docx
    d = docx.Document(path)
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.extend(c.text for c in row.cells)
    return " ".join(parts)


def words(t: str):
    return re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", t.lower())


def ngrams(w, n):
    return [tuple(w[i:i + n]) for i in range(len(w) - n + 1)]


def longest_shared_run(a, b, cap=60):
    bset = {}
    for n in (5,):
        pass
    best = 0
    bgrams = set(ngrams(b, 5))
    i = 0
    while i < len(a) - 4:
        if tuple(a[i:i + 5]) in bgrams:
            j = 5
            bs = " ".join(b)
            while i + j < len(a) and j < cap and (" ".join(a[i:i + j + 1]) in bs):
                j += 1
            best = max(best, j)
            i += j
        else:
            i += 1
    return best


def main():
    tex = Path(sys.argv[1]).read_text(encoding="utf8")
    label = sys.argv[3] if len(sys.argv) > 3 else ""
    paper = detex(tex)
    report = docx_text(sys.argv[2])
    pw, rw = words(paper), words(report)
    out = {}
    for n in (8, 5):
        pg = ngrams(pw, n)
        rset = set(ngrams(rw, n))
        out[f"overlap_{n}gram_%"] = 100 * sum(g in rset for g in pg) / max(1, len(pg))
    out["longest_shared_run_words"] = longest_shared_run(pw, rw)
    g6 = ngrams(pw, 6)
    from collections import Counter
    c = Counter(g6)
    out["internal_repeat_6gram_%"] = 100 * sum(1 for g in g6 if c[g] > 1) / max(1, len(g6))
    low = " " + " ".join(pw) + " "
    lowraw = paper.lower()
    hits = {}
    for s in STOCK:
        k = len(re.findall(r"(?<![a-z])" + re.escape(s) + r"(?![a-z])", lowraw))
        if k:
            hits[s] = k
    out["stock_phrases_per_1000_words"] = 1000 * sum(hits.values()) / max(1, len(pw))
    sents = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(])", paper) if len(words(s)) >= 3]
    lens = [len(words(s)) for s in sents]
    out["sentences"] = len(sents)
    out["mean_sentence_len"] = statistics.mean(lens)
    out["sentence_len_CV"] = statistics.pstdev(lens) / statistics.mean(lens)
    out["connective_openers_%"] = 100 * sum(s.lower().startswith(CONNECTIVE_OPENERS) for s in sents) / len(sents)
    out["words"] = len(pw)
    print(f"== {label} ==")
    for k, v in out.items():
        print(f"{k:32s} {v:.2f}" if isinstance(v, float) else f"{k:32s} {v}")
    print("stock phrase hits:", dict(sorted(hits.items(), key=lambda x: -x[1])))


if __name__ == "__main__":
    main()
