r"""Build paper.docx (and the plain IEEE reference list) from main.tex.

The LaTeX source is the single source of truth. This script
  1. inlines the algorithm files and converts them to bordered tables,
  2. resolves \ref / \eqref / \cite to IEEE-style numbers exactly as LaTeX
     with IEEEtran.bst would (citation order = order of first citation),
  3. formats the bibliography in IEEE style from references.bib,
  4. converts the result with pandoc (equations become native Word math), and
  5. post-processes the DOCX with python-docx: US-letter page, IEEE margins,
     Times New Roman 10 pt, two columns for the body, a full-width section for
     Fig. 1, IEEE-style headings and captions.

Requires: pypandoc_binary, python-docx.   Run:  python tools/build_docx.py
"""
import copy
import re
from pathlib import Path

import pypandoc
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
B = "\\"


def roman(n):
    vals = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out


# ------------------------------------------------------------------ source
src = (ROOT / "main.tex").read_text(encoding="utf8")
src = re.sub(r"(?<!\\)%.*", "", src)
src = re.sub(r"\\input\{([^}]*)\}",
             lambda m: (ROOT / f"{m.group(1)}.tex").read_text(encoding="utf8"), src)

# ------------------------------------------------------------------ numbering
labels = {}
sec = sub = fig = tab = alg = eq = 0
token = re.compile(r"\\(section\*?|subsection|begin\{(figure\*?|table|algorithm)\}|label)\{?([^}]*)\}?")
current = None
for m in re.finditer(r"\\section\*?\{|\\subsection\{|\\begin\{(?:figure\*?|table|algorithm|equation|align)\}|\\label\{([^}]*)\}", src):
    t = m.group(0)
    if t.startswith(B + "section*"):
        current = None
    elif t.startswith(B + "section"):
        sec += 1; sub = 0; current = ("sec", roman(sec))
    elif t.startswith(B + "subsection"):
        sub += 1; current = ("sec", f"{roman(sec)}-{chr(64 + sub)}")
    elif "figure" in t:
        current = ("fig", None)
    elif "{table}" in t:
        current = ("tab", None)
    elif "algorithm" in t:
        current = ("alg", None)
    elif "equation" in t or "align" in t:
        current = ("eq", None)
    else:
        lab = m.group(1)
        kind = lab.split(":")[0]
        if kind == "sec":
            labels[lab] = current[1]
        elif kind == "fig":
            fig += 1; labels[lab] = str(fig)
        elif kind == "tab":
            tab += 1; labels[lab] = roman(tab)
        elif kind == "alg":
            alg += 1; labels[lab] = str(alg)
        elif kind == "eq":
            eq += 1; labels[lab] = str(eq)
        elif kind == "prop":
            labels[lab] = "1"

# citation order
order = []
for m in re.finditer(r"\\cite\{([^}]*)\}", src):
    for k in m.group(1).split(","):
        k = k.strip()
        if k not in order:
            order.append(k)
cnum = {k: i + 1 for i, k in enumerate(order)}

# ------------------------------------------------------------------ bibliography
bibtxt = (ROOT / "references.bib").read_text(encoding="utf8")


def parse_bib(t):
    entries = {}
    for m in re.finditer(r"^@(\w+)\{([^,]+),(.*?)^\}", t, flags=re.M | re.S):
        typ, key, body = m.group(1).lower(), m.group(2).strip(), m.group(3)
        fields, i = {}, 0
        for fm in re.finditer(r"(\w+)\s*=\s*", body):
            pass
        pos = 0
        while True:
            fm = re.compile(r"\s*(\w+)\s*=\s*").match(body, pos)
            if not fm:
                break
            name = fm.group(1).lower()
            pos = fm.end()
            if body[pos] == "{":
                depth, j = 0, pos
                while True:
                    if body[j] == "{":
                        depth += 1
                    elif body[j] == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                val = body[pos + 1:j]
                pos = j + 1
            else:
                vm = re.compile(r"[^,\n]+").match(body, pos)
                val = vm.group(0).strip()
                pos = vm.end()
            fields[name] = val.strip()
            cm = re.compile(r"\s*,").match(body, pos)
            if cm:
                pos = cm.end()
        entries[key] = (typ, fields)
    return entries


BIB = parse_bib(bibtxt)
MONTHS = {"jan": "Jan.", "feb": "Feb.", "mar": "Mar.", "apr": "Apr.", "may": "May", "jun": "Jun.",
          "jul": "Jul.", "aug": "Aug.", "sep": "Sep.", "oct": "Oct.", "nov": "Nov.", "dec": "Dec."}


def fmt_name(n):
    n = n.strip()
    if n == "others":
        return None
    if n.startswith("{") and n.endswith("}"):
        return n[1:-1]
    if "," in n:
        last, first = [x.strip() for x in n.split(",", 1)]
    else:
        parts = n.split()
        last, first = parts[-1], " ".join(parts[:-1])
    inits = []
    for part in re.split(r"\s+", first):
        if not part:
            continue
        if "-" in part:
            inits.append("-".join(p[0] + "." for p in part.split("-") if p))
        elif part.endswith(".") and len(part) <= 3:
            inits.append(part)
        else:
            inits.append(part[0] + ".")
    return (" ".join(inits) + " " + last).strip()


def fmt_authors(a):
    raw = [x for x in re.split(r"\s+and\s+", a)]
    names = [fmt_name(x) for x in raw]
    etal = None in names
    names = [x for x in names if x]
    if len(names) > 6:
        names, etal = names[:1], True
    if etal:
        return ", ".join(names) + " \\textit{et al.}"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + ", and " + names[-1]


def fmt_entry(key):
    typ, f = BIB[key]
    au = fmt_authors(f["author"]) if "author" in f else ""
    title = f.get("title", "")
    year = f.get("year", "")
    mon = MONTHS.get(f.get("month", "").lower(), "")
    date = f"{mon} {year}".strip()
    pages = f.get("pages", "").replace("--", "–")
    pp = f"pp. {pages}" if pages else ""
    doi = f"doi: {f['doi']}." if "doi" in f else ""
    parts = []
    if typ == "article":
        s = f"{au}, ``{title},'' \\textit{{{f['journal']}}}"
        if "volume" in f:
            s += f", vol. {f['volume']}"
        if "number" in f:
            s += f", no. {f['number']}"
        if pp:
            s += f", {pp}"
        s += f", {date}."
    elif typ == "inproceedings":
        s = f"{au}, ``{title},'' in \\textit{{{f['booktitle']}}}"
        if "volume" in f:
            s += f", vol. {f['volume']}"
        if "address" in f:
            s += f", {f['address']}"
        s += f", {year}"
        if pp:
            s += f", {pp}"
        s += "."
    elif typ == "techreport":
        s = f"{au}, ``{title},'' {f['institution']}"
        if "address" in f:
            s += f", {f['address']}"
        if "number" in f:
            s += f", Tech. Rep. {f['number']}"
        s += f", {date}."
        if "url" in f:
            s += f" [Online]. Available: \\url{{{f['url']}}}"
    elif typ == "book":
        s = f"{au}, \\textit{{{title}}}. {f.get('address', '')}: {f.get('publisher', '')}, {year}."
    else:  # misc
        s = f"{au}, ``{title},'' {f.get('howpublished', '')}, {date}."
        if "note" in f:
            s += f" {f['note']}."
    if doi:
        s += f" {doi}"
    return s


ref_items = [fmt_entry(k) for k in order]

# ------------------------------------------------------------------ transform LaTeX for pandoc
doc = src
pre, body = doc.split(B + "begin{document}", 1)
body = body.split(B + "end{document}")[0]
macros = "\n".join(re.findall(r"\\newcommand.*", pre))

title = re.search(r"\\title\{(.*?)\}\n", body, flags=re.S).group(1)
body = re.sub(r"\\title\{.*?\}\n", "", body, count=1, flags=re.S)
body = re.sub(r"\\author\{.*?\n\}\n", "", body, count=1, flags=re.S)
body = body.replace(B + "maketitle", "")
authors = "Aditya Singh, Tarun Kumar, Akash Yadav, Dhanush and Sonu Kumar"
affil = "Department of Computer Science and Engineering, Lovely Professional University, Phagwara, Punjab, India"

body = re.sub(r"\\begin\{abstract\}\s*(.*?)\\end\{abstract\}",
              lambda m: "ABSTRACTPARA " + m.group(1).strip() + "\n\n", body, flags=re.S)
body = re.sub(r"\\begin\{IEEEkeywords\}\s*(.*?)\\end\{IEEEkeywords\}",
              lambda m: "KEYWORDSPARA " + m.group(1).strip() + "\n\n", body, flags=re.S)
body = re.sub(r"\\IEEEPARstart\{(.)\}\{([^}]*)\}", r"\1\2", body)
body = body.replace(B + "checkmark", "✓")

# algorithms -> tables
def alg_to_table(m):
    block = m.group(0)
    cap = re.search(r"\\caption\{(.*?)\}\n", block).group(1)
    lab = re.search(r"\\label\{(alg:[^}]*)\}", block).group(1)
    lines = re.search(r"\\begin\{algorithmic\}\[1\](.*?)\\end\{algorithmic\}", block, flags=re.S).group(1)
    out, depth, n = [], 0, 0
    for raw in lines.strip().split("\n"):
        ln = raw.strip()
        if not ln:
            continue
        ln = re.sub(r"\\Comment\{(.*)\}\s*$", r" \\hfill $\\triangleright$ \1", ln)
        if ln.startswith(B + "Require"):
            out.append(r"\textbf{Input:} " + ln[len("\\Require"):].strip()); continue
        if ln.startswith(B + "Ensure"):
            out.append(r"\textbf{Output:} " + ln[len("\\Ensure"):].strip()); continue
        if ln.startswith(B + "EndFor") or ln.startswith(B + "EndIf"):
            depth -= 1
            n += 1
            out.append(f"{n}:\\ " + "\\quad " * depth + r"\textbf{end " + ("for" if "For" in ln else "if") + "}")
            continue
        inline_if = re.match(r"\\If\{(.*)\}\s*(.*?)\s*\\EndIf$", ln)
        if inline_if:
            n += 1
            out.append(f"{n}:\\ " + "\\quad " * depth + r"\textbf{if} " + inline_if.group(1) + r" \textbf{then} " + inline_if.group(2))
            continue
        mm = re.match(r"\\(If|ElsIf|For)\{", ln)
        if mm:
            # take the balanced {...} argument; a greedy regex breaks on lines such as
            # \ElsIf{$f(a)$} \State $t \gets \mathsf{T}$
            kw, k, lvl = mm.group(1), mm.end(), 1
            while k < len(ln) and lvl:
                lvl += {"{": 1, "}": -1}.get(ln[k], 0)
                k += 1
            cond, rest = ln[mm.end():k - 1], ln[k:]
            if kw == "ElsIf":
                depth -= 1
            n += 1
            word = {"If": r"\textbf{if}", "ElsIf": r"\textbf{else if}", "For": r"\textbf{for}"}[kw]
            tail = r" \textbf{then}" if kw != "For" else r" \textbf{do}"
            out.append(f"{n}:\\ " + "\\quad " * depth + f"{word} {cond}{tail}")
            depth += 1
            if rest.strip():
                st = rest.strip().replace(B + "State ", "")
                n += 1
                out.append(f"{n}:\\ " + "\\quad " * depth + st)
            continue
        if ln.startswith(B + "Else"):
            n += 1
            out.append(f"{n}:\\ " + "\\quad " * (depth - 1) + r"\textbf{else}")
            rest = ln[len("\\Else"):].strip().replace(B + "State ", "")
            if rest:
                n += 1
                out.append(f"{n}:\\ " + "\\quad " * depth + rest)
            continue
        ln = ln.replace(B + "State ", "").replace(B + "Return", r"\textbf{return}")
        ln = re.sub(r"\\Call\{(.*?)\}\{(.*?)\}", r"\1(\2)", ln)
        ln = ln.replace(r"\textbf{continue}", r"\textbf{continue}").replace(r"\textbf{break}", r"\textbf{break}")
        n += 1
        out.append(f"{n}:\\ " + "\\quad " * depth + ln)
    rows = " \\\\\n".join(out)
    return (f"\\begin{{table}}\n\\caption{{ALGCAP {labels[lab]}: {cap}}}\n"
            f"\\begin{{tabular}}{{l}}\n\\hline\n{rows} \\\\\n\\hline\n\\end{{tabular}}\n\\end{{table}}\n")


body = re.sub(r"\\begin\{algorithm\}.*?\\end\{algorithm\}", alg_to_table, body, flags=re.S)
body = re.sub(r"\\textsc\{([^}]*)\}", lambda m: r"\mathrm{" + m.group(1) + "}", body)

# captions with IEEE numbering
def number_caption(env, prefix):
    def rep(m):
        block = m.group(0)
        lab = re.search(r"\\label\{([^}]*)\}", block)
        if not lab or "ALGCAP" in block:
            return block
        num = labels[lab.group(1)]
        return block.replace(B + "caption{", B + "caption{" + prefix.format(num), 1)
    return rep


body = re.sub(r"\\begin\{figure\*?\}.*?\\end\{figure\*?\}", number_caption("fig", "Fig. {}. "), body, flags=re.S)
body = re.sub(r"\\begin\{table\}.*?\\end\{table\}", number_caption("tab", "TABLE {}: "), body, flags=re.S)
body = body.replace("ALGCAP ", "Algorithm ")
body = re.sub(r"\\begin\{figure\*\}", r"\\begin{figure}", body).replace(B + "end{figure*}", B + "end{figure}")
body = re.sub(r"\\includegraphics(\[[^]]*\])?\{([^}]*)\}", lambda m: r"\includegraphics{" + m.group(2) + ".png}", body)
# table notes (parbox) -> paragraph after the table
body = re.sub(r"(?:\\\\\[2pt\]|\\vspace\{2pt\})\s*\\parbox\{\\columnwidth\}\{\\scriptsize (.*?)\}\n\\end\{table\}",
              lambda m: "\\end{table}\n\nTABLENOTE " + m.group(1) + "\n", body, flags=re.S)
# custom ragged column type L{w} -> p{w}; drop spacing tweaks pandoc cannot read
body = re.sub(r"(?<![A-Za-z\\])L\{([^}]*)\}", r"p{\1}", body)
body = re.sub(r"\\renewcommand\{\\arraystretch\}\{[^}]*\}", "", body)
body = re.sub(r"\\resizebox\{\\columnwidth\}\{!\}\{%?", "", body)
for cmd in ("centering", "footnotesize", "scriptsize", "small", "toprule", "midrule", "bottomrule"):
    body = body.replace(B + cmd, "\\hline" if cmd.endswith("rule") else "")
body = re.sub(r"\\setlength\{\\tabcolsep\}\{[^}]*\}", "", body)
body = re.sub(r"\{@\{\}([^}]*)@\{\}\}", r"{\1}", body)
body = re.sub(r"@\{\}", "", body)

# section titles with Roman numbers
s_i = 0
def sec_rep(m):
    global s_i, sub_i
    s_i += 1
    sub_i = 0
    return f"\\section*{{{roman(s_i)}. {m.group(1)}}}"
sub_i = 0
def sub_rep(m):
    global sub_i
    sub_i += 1
    return f"\\subsection*{{{chr(64 + sub_i)}. {m.group(1)}}}"
out, pos = [], 0
for m in re.finditer(r"\\section\{([^}]*)\}|\\subsection\{([^}]*)\}", body):
    out.append(body[pos:m.start()])
    if m.group(1) is not None:
        out.append(sec_rep(m))
    else:
        class M:  # tiny shim
            pass
        mm = M(); mm.group = lambda i, g=m.group(2): g
        out.append(sub_rep(mm))
    pos = m.end()
out.append(body[pos:])
body = "".join(out)

# equation numbers
body = re.sub(r"\\label\{(eq:[^}]*)\}", lambda m: f"\\quad ({labels[m.group(1)]})", body)
body = re.sub(r"\\label\{[^}]*\}", "", body)
body = re.sub(r"\\eqref\{([^}]*)\}", lambda m: f"({labels[m.group(1)]})", body)
body = re.sub(r"\\ref\{([^}]*)\}", lambda m: labels[m.group(1)], body)
body = re.sub(r"\\cite\{([^}]*)\}",
              lambda m: ", ".join(f"[{cnum[k.strip()]}]" for k in m.group(1).split(",")), body)
body = re.sub(r"\\begin\{IEEEproof\}", r"\\textit{Proof:} ", body).replace(B + "end{IEEEproof}", r" $\blacksquare$")
body = re.sub(r"\\begin\{definition\}\[([^]]*)\]", r"\\textit{Definition 1 (\1):} ", body).replace(B + "end{definition}", "")
body = re.sub(r"\\begin\{proposition\}\[([^]]*)\]\s*(.*?)\s*\\end\{proposition\}",
              lambda m: r"\textit{Proposition 1 (" + m.group(1) + "):} \\textit{" + " ".join(m.group(2).split()) + "}",
              body, flags=re.S)
body = body.replace(B + "bibliographystyle{IEEEtran}", "")
refs_tex = "\n\n".join(f"REFITEM [{i + 1}] {r}" for i, r in enumerate(ref_items))
body = body.replace(B + "bibliography{references}", "\\section*{References}\n\n" + refs_tex)

header = (f"TITLEPARA {title}\n\nAUTHORPARA {authors}\n\nAFFILPARA {affil}\n\n")
full = macros + "\n" + r"\begin{document}" + "\n" + header + body + "\n" + r"\end{document}" + "\n"
build = ROOT / "tools" / "_build"
build.mkdir(exist_ok=True)
(build / "pandoc_input.tex").write_text(full, encoding="utf8")

out_docx = ROOT / "paper.docx"
pypandoc.convert_file(str(build / "pandoc_input.tex"), "docx", format="latex",
                      outputfile=str(out_docx), extra_args=[f"--resource-path={ROOT}"])

# ------------------------------------------------------------------ plain-text IEEE bibliography
def unlatex(s):
    s = s.replace(r"\textit{et al.}", "et al.")
    s = re.sub(r"\\url\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\texttt\{\\\$([^}]*)\}", r"$\1", s)
    s = re.sub(r"\\textit\{([^}]*)\}", r"\1", s)
    acc = {r'{\"u}': "ü", r'{\"a}': "ä", r'{\"e}': "ë", r"{\`e}": "è", r"{\u{g}}": "ğ", r'\"u': "ü"}
    for a, b in acc.items():
        s = s.replace(a, b)
    s = s.replace("``", "\u201c").replace("''", "\u201d").replace(r"\&", "&").replace(r"\#", "#")
    s = s.replace("{", "").replace("}", "").replace("--", "–")
    return s

(ROOT / "references_ieee.txt").write_text(
    "\n".join(f"[{i + 1}] {unlatex(r)}" for i, r in enumerate(ref_items)) + "\n", encoding="utf8")

# ------------------------------------------------------------------ DOCX post-processing
d = Document(str(out_docx))
FONT = "Times New Roman"


def set_font(run_or_style, size=None, bold=None, italic=None):
    f = run_or_style.font
    f.name = FONT
    rpr = run_or_style.element.get_or_add_rPr() if hasattr(run_or_style.element, "get_or_add_rPr") else None
    if rpr is not None:
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts"); rpr.append(rfonts)
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rfonts.set(qn(a), FONT)
    if size:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if italic is not None:
        f.italic = italic


for st in d.styles:
    try:
        if st.type == 1:
            set_font(st, 10)
            st.font.color.rgb = None
    except Exception:
        pass
for name, size, bold, italic in [("Normal", 10, None, None), ("Body Text", 10, None, None),
                                 ("First Paragraph", 10, None, None), ("Compact", 9, None, None),
                                 ("Heading 1", 10, False, False), ("Heading 2", 10, False, True),
                                 ("Heading 3", 10, False, True), ("Table Caption", 8, None, None),
                                 ("Image Caption", 8, None, None), ("Source Code", 8, None, None)]:
    if name in [s.name for s in d.styles]:
        st = d.styles[name]
        set_font(st, size, bold, italic)
        pf = st.paragraph_format
        pf.space_before = Pt(2 if name.startswith("Heading") is False else 8)
        pf.space_after = Pt(2 if name.startswith("Heading") is False else 4)
        if name in ("Normal", "Body Text", "First Paragraph"):
            pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf.first_line_indent = Inches(0.14)
            pf.line_spacing = 1.0
        if name == "Heading 1":
            pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
            st.font.small_caps = True
        if name in ("Table Caption",):
            pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
            st.font.small_caps = True
        if name == "Image Caption":
            pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
            st.font.italic = False
if "Source Code" in [s.name for s in d.styles]:
    sc = d.styles["Source Code"]
    sc.font.name = "Courier New"
    sc.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    sc.paragraph_format.first_line_indent = Inches(0)
if "Verbatim Char" in [s.name for s in d.styles]:
    vc = d.styles["Verbatim Char"]
    vc.font.name = "Courier New"
    vc.font.size = Pt(7)

sec0 = d.sections[0]
sec0.page_width, sec0.page_height = Inches(8.5), Inches(11)
sec0.top_margin, sec0.bottom_margin = Inches(0.75), Inches(1.0)
sec0.left_margin = sec0.right_margin = Inches(0.625)


def set_cols(sect_pr, num, space_in=0.25):
    cols = sect_pr.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols"); sect_pr.append(cols)
    cols.set(qn("w:num"), str(num))
    cols.set(qn("w:space"), str(int(space_in * 1440)))


def section_break_after(par, num_cols):
    """End a section at `par`; the section that ends here gets `num_cols` columns."""
    body_sectpr = d.sections[-1]._sectPr
    new = copy.deepcopy(body_sectpr)
    typ = new.find(qn("w:type"))
    if typ is None:
        typ = OxmlElement("w:type"); new.insert(0, typ)
    typ.set(qn("w:val"), "continuous")
    set_cols(new, num_cols)
    ppr = par._p.get_or_add_pPr()
    ppr.append(new)


def para_text(p):
    return "".join(r.text for r in p.runs)


def strip_lead(p, tag):
    """Remove `tag` from the start of a paragraph even if it spans several runs."""
    left = len(tag)
    for r in p.runs:
        if left <= 0:
            break
        take = min(left, len(r.text))
        r.text = r.text[take:]
        left -= take


def size_all_runs(p, size_pt):
    for r in p._p.iter(qn("w:r")):
        rpr = r.find(qn("w:rPr"))
        if rpr is None:
            rpr = OxmlElement("w:rPr"); r.insert(0, rpr)
        for tagname in ("w:sz", "w:szCs"):
            el = rpr.find(qn(tagname))
            if el is None:
                el = OxmlElement(tagname); rpr.append(el)
            el.set(qn("w:val"), str(int(size_pt * 2)))


paras = d.paragraphs
for p in paras:
    t = p.text
    for tag, size, bold, italic, align in [("TITLEPARA ", 22, False, False, WD_ALIGN_PARAGRAPH.CENTER),
                                           ("AUTHORPARA ", 11, False, False, WD_ALIGN_PARAGRAPH.CENTER),
                                           ("AFFILPARA ", 10, False, True, WD_ALIGN_PARAGRAPH.CENTER)]:
        if t.startswith(tag):
            for r in p.runs:
                r.text = r.text.replace(tag, "")
                set_font(r, size, bold, italic)
            p.alignment = align
            p.paragraph_format.first_line_indent = Inches(0)
            p.paragraph_format.space_after = Pt(6 if tag != "AFFILPARA " else 14)
    for tag, lead in [("ABSTRACTPARA ", "Abstract—"), ("KEYWORDSPARA ", "Index Terms—")]:
        if t.startswith(tag):
            first = True
            for r in p.runs:
                if tag in r.text:
                    r.text = r.text.replace(tag, "")
                set_font(r, 9, True, None)
            lead_run = p.runs[0]._r
            new_r = copy.deepcopy(lead_run)
            lead_run.addprevious(new_r)
            from docx.text.run import Run
            nr = Run(new_r, p)
            nr.text = lead
            set_font(nr, 9, True, True)
            p.paragraph_format.first_line_indent = Inches(0)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if t.startswith("REFITEM "):
        strip_lead(p, "REFITEM ")
        for r in p.runs:
            set_font(r, 8)
        size_all_runs(p, 8)
        p.paragraph_format.first_line_indent = Inches(-0.25)
        p.paragraph_format.left_indent = Inches(0.25)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if t.startswith("TABLENOTE "):
        strip_lead(p, "TABLENOTE ")
        for r in p.runs:
            set_font(r, 7.5)
        size_all_runs(p, 7.5)
        p.paragraph_format.first_line_indent = Inches(0)

# images: full width for Fig. 1 section, column width otherwise
from docx.shared import Emu
for shape in d.inline_shapes:
    w, h = shape.width, shape.height
    target = Inches(3.45)
    shape.width, shape.height = target, Emu(int(h * target / w))

# section layout: title block 1 col; body 2 cols; Fig. 1 full width (own section)
paras = d.paragraphs
kw = next(p for p in paras if p.text.startswith("Index Terms—"))
fig1_par = None
for i, p in enumerate(paras):
    if p._p.xpath(".//pic:pic") and i + 1 < len(paras):
        fig1_par = p
        break
section_break_after(paras[[p._p for p in paras].index(next(q for q in paras if q.text.startswith(affil))._p)], 1)
if fig1_par is not None:
    # enlarge Fig. 1 and give it a one-column section of its own
    shp = fig1_par._p.xpath(".//wp:extent")
    for shape in d.inline_shapes:
        if shape._inline is fig1_par._p.xpath(".//wp:inline")[0]:
            w, h = shape.width, shape.height
            shape.width, shape.height = Inches(7.0), Emu(int(h * Inches(7.0) / w))
    idx = [p._p for p in paras].index(fig1_par._p)
    before = paras[idx - 1]
    section_break_after(before, 2)
    caption = paras[idx + 1]
    section_break_after(caption, 1)
set_cols(d.sections[-1]._sectPr, 2)
_last = d.sections[-1]._sectPr
_typ = _last.find(qn("w:type"))
if _typ is None:
    _typ = OxmlElement("w:type"); _last.insert(0, _typ)
_typ.set(qn("w:val"), "continuous")


def set_col_widths(tbl, widths_in):
    """Fixed layout with explicit absolute widths, so no viewer can spill past the column."""
    tblpr = tbl._tbl.tblPr
    for old in tblpr.findall(qn("w:tblLayout")) + tblpr.findall(qn("w:tblW")):
        tblpr.remove(old)
    tblw = OxmlElement("w:tblW"); tblw.set(qn("w:w"), str(int(sum(widths_in) * 1440))); tblw.set(qn("w:type"), "dxa")
    tblpr.append(tblw)
    layout = OxmlElement("w:tblLayout"); layout.set(qn("w:type"), "fixed"); tblpr.append(layout)
    grid = tbl._tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths_in):
        gc.set(qn("w:w"), str(int(w * 1440)))
    for row in tbl.rows:
        for cell, w in zip(row.cells, widths_in):
            cell.width = Inches(w)


COLW = 3.35
for tbl in d.tables:
    n = len(tbl.columns)
    if n >= 5:
        first = 0.95
        set_col_widths(tbl, [first] + [(COLW - first) / (n - 1)] * (n - 1))
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    size_all_runs(p, 7)
    else:
        # keep pandoc's relative column proportions, scaled to one text column
        raw = [int(gc.get(qn("w:w")) or 1) for gc in tbl._tbl.tblGrid.findall(qn("w:gridCol"))]
        tot = float(sum(raw)) or 1.0
        set_col_widths(tbl, [COLW * r / tot for r in raw])

# equations: give every math run an explicit math font so viewers without a
# default math font (WPS, older Word, LibreOffice) do not fall back to Times
MNS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
for mr in d.element.body.iter("{%s}r" % MNS):
    wrpr = mr.find(qn("w:rPr"))
    if wrpr is None:
        wrpr = OxmlElement("w:rPr")
        mrpr = mr.find("{%s}rPr" % MNS)
        if mrpr is not None:
            mrpr.addnext(wrpr)
        else:
            mr.insert(0, wrpr)
    rf = wrpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); wrpr.insert(0, rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), "Cambria Math")
_settings = d.settings.element
if _settings.find("{%s}mathPr" % MNS) is None:
    from lxml import etree
    mp = etree.SubElement(_settings, "{%s}mathPr" % MNS)
    etree.SubElement(mp, "{%s}mathFont" % MNS).set("{%s}val" % MNS, "Cambria Math")
    etree.SubElement(mp, "{%s}dispDef" % MNS)

# tables: borders, font size, autofit
for tbl in d.tables:
    tbl.style = d.styles["Table"] if "Table" in [s.name for s in d.styles] else tbl.style
    tblpr = tbl._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "bottom"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "6"); el.set(qn("w:color"), "000000")
        borders.append(el)
    tblpr.append(borders)
    for row in tbl.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.first_line_indent = Inches(0)
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                for r in p.runs:
                    set_font(r, 8)

d.core_properties.title = "BharatGov Intelligence"
d.core_properties.author = authors
d.save(str(out_docx))
print("wrote", out_docx)
print("labels:", len(labels), "citations:", len(order))
