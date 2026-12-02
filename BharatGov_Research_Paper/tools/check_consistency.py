r"""Static consistency checks for the LaTeX project (no TeX engine required).

Checks: every \cite key exists in references.bib; every bib entry is cited;
every \ref/\eqref target has a \label; every label is referenced; every figure
and \input file exists; environments and braces are balanced; algorithmic
If/For blocks are closed.

Run:  python tools/check_consistency.py
"""
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
tex_files = [root / "main.tex"] + sorted((root / "algorithms").glob("*.tex"))
text = {f: f.read_text(encoding="utf8") for f in tex_files}
COMMENT = re.compile(r"(?<!\\)%.*")
alltex = "\n".join(COMMENT.sub("", t) for t in text.values())
bib = (root / "references.bib").read_text(encoding="utf8")

problems = []
cites = []
for m in re.finditer(r"\\cite\{([^}]*)\}", alltex):
    cites += [k.strip() for k in m.group(1).split(",")]
bibkeys = re.findall(r"^@\w+\{([^,]+),", bib, flags=re.M)
for k in sorted(set(cites) - set(bibkeys)):
    problems.append(f"cite key missing from bib: {k}")
for k in sorted(set(bibkeys) - set(cites)):
    problems.append(f"bib entry never cited: {k}")

labels = re.findall(r"\\label\{([^}]*)\}", alltex)
refs = re.findall(r"\\(?:ref|eqref)\{([^}]*)\}", alltex)
for r in sorted(set(refs) - set(labels)):
    problems.append(f"undefined reference: {r}")
for lab in sorted(l for l in set(labels) - set(refs) if not l.startswith("sec:")):
    problems.append(f"label never referenced: {lab}")
for d in sorted({lab for lab in labels if labels.count(lab) > 1}):
    problems.append(f"duplicate label: {d}")

for g in re.findall(r"\\includegraphics(?:\[[^]]*\])?\{([^}]*)\}", alltex):
    for ext in ("pdf", "svg", "png"):
        if not (root / f"{g}.{ext}").exists():
            problems.append(f"missing figure: {g}.{ext}")
for i in re.findall(r"\\input\{([^}]*)\}", alltex):
    if not (root / f"{i}.tex").exists():
        problems.append(f"missing input: {i}.tex")

for f, t in text.items():
    body = re.sub(r"\\begin\{verbatim\}.*?\\end\{verbatim\}", "", t, flags=re.S)
    body = COMMENT.sub("", body).replace("\\{", "").replace("\\}", "")
    if body.count("{") != body.count("}"):
        problems.append(f"unbalanced braces in {f.name}: {body.count('{')} vs {body.count('}')}")
    stack = []
    for m in re.finditer(r"\\(begin|end)\{([^}]*)\}", body):
        if m.group(1) == "begin":
            stack.append(m.group(2))
        elif not stack or stack.pop() != m.group(2):
            problems.append(f"environment mismatch in {f.name} at end{{{m.group(2)}}}")
    if stack:
        problems.append(f"unclosed environments in {f.name}: {stack}")
    for cmd in ("If", "For", "While"):
        opened = len(re.findall(r"\\" + cmd + r"\{", body))
        closed = len(re.findall(r"\\End" + cmd + r"\b", body))
        if opened != closed:
            problems.append(f"{f.name}: {cmd} opened {opened}, closed {closed}")
    for ch in ("\x08", "\x0c", "\t\t\t\t"):
        if ch in t and ch != "\t\t\t\t":
            problems.append(f"control character {ch!r} in {f.name}")

n = lambda p: len(re.findall(p, alltex))
print(f"citations used: {len(set(cites))}, bib entries: {len(bibkeys)}, labels: {len(set(labels))}")
print(f"equations: {n(r'label\{eq:')}, figures: {n(r'label\{fig:')}, "
      f"tables: {n(r'label\{tab:')}, algorithms: {n(r'label\{alg:')}")
print("\n".join(problems) if problems else "no problems found")
sys.exit(1 if problems else 0)
