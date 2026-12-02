"""Generate the five original technical figures for the BharatGov Intelligence paper.

Each figure is written as vector PDF (for LaTeX), vector SVG (for editing / archiving)
and a 600-dpi PNG (for the DOCX build). All figures are monochrome-safe: white boxes,
black strokes, light-grey grouping bands, and dashed lines for data-store links.

Run:  python make_figures.py
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

OUT = Path(__file__).resolve().parent
plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "pdf.fonttype": 42,  # embed TrueType so text stays selectable/editable
    "ps.fonttype": 42,
    "svg.fonttype": "none",
})

LW = 0.7          # stroke width for boxes
ALW = 0.7         # stroke width for arrows
BAND = "#EDEDED"  # grouping band (prints as light grey)
SHADE = "#D9D9D9" # emphasised box fill


def new_fig(w, h):
    fig = plt.figure(figsize=(w, h))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, text, fs=6.5, fill="white", bold=False, ls="-", round_=True, italic=False):
    """Box with lower-left corner (x, y). Returns geometry dict."""
    style = "round,pad=0.0,rounding_size=0.05" if round_ else "square,pad=0.0"
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style, linewidth=LW,
                                edgecolor="black", facecolor=fill, linestyle=ls, zorder=3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, zorder=4,
            fontweight="bold" if bold else "normal", style="italic" if italic else "normal",
            linespacing=1.15)
    return dict(x=x, y=y, w=w, h=h, cx=x + w / 2, cy=y + h / 2,
                l=x, r=x + w, t=y + h, b=y)


def band(ax, x, y, w, h, label, fs=6.2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.0,rounding_size=0.06",
                                linewidth=0.5, edgecolor="#777777", facecolor=BAND, zorder=1))
    ax.text(x + 0.06, y + h - 0.05, label, ha="left", va="top", fontsize=fs, style="italic", zorder=2)


def path(ax, pts, dashed=False, head=True, lw=ALW, label=None, lpos=None, lfs=5.6, both=False):
    """Orthogonal/polyline connector through pts; arrowhead at the last point."""
    ls = (0, (3, 2)) if dashed else "-"
    xs, ys = zip(*pts)
    ax.plot(xs[:-1] + (xs[-1],), ys[:-1] + (ys[-1],), color="black", lw=lw, linestyle=ls,
            zorder=2, solid_capstyle="butt")
    if head:
        ax.annotate("", xy=pts[-1], xytext=pts[-2],
                    arrowprops=dict(arrowstyle="-|>,head_length=0.35,head_width=0.18",
                                    lw=lw, color="black", shrinkA=0, shrinkB=0), zorder=5)
    if both:
        ax.annotate("", xy=pts[0], xytext=pts[1],
                    arrowprops=dict(arrowstyle="-|>,head_length=0.35,head_width=0.18",
                                    lw=lw, color="black", shrinkA=0, shrinkB=0), zorder=5)
    if label:
        lx, ly = lpos
        ax.text(lx, ly, label, fontsize=lfs, ha="center", va="center", zorder=6,
                bbox=dict(boxstyle="square,pad=0.08", fc="white", ec="none"))


def save(fig, name):
    for ext in ("pdf", "svg"):
        fig.savefig(OUT / f"{name}.{ext}")
    fig.savefig(OUT / f"{name}.png", dpi=600)
    plt.close(fig)
    print("wrote", name)


# ---------------------------------------------------------------- Figure 1
def fig1():
    W, H = 7.16, 3.35
    fig, ax = new_fig(W, H)
    bw, bh, pitch, x0 = 0.90, 0.50, 1.005, 0.07
    X = [x0 + i * pitch for i in range(7)]
    y1, y2, y3 = 2.55, 1.55, 0.30  # box bottoms

    band(ax, 0.03, y1 - 0.12, X[5] + bw + 0.06 - 0.03, bh + 0.33, "A. Query understanding and multilingual retrieval")
    band(ax, 0.03, y2 - 0.12, X[5] + bw + 0.06 - 0.03, bh + 0.33, "B. Reasoning, ranking and grounded response")
    band(ax, 0.03, y3 - 0.12, X[6] + bw + 0.04 - 0.03, bh + 0.33, "C. Optional document understanding and consistency checking")

    r1 = [
        "Citizen query\n(English / Hindi /\nPunjabi)",
        "FastAPI gateway\n+ Pydantic\nvalidation",
        "Intent and entity\nextraction\n(attributes $A$)",
        "Script identification\nand normalisation",
        "Multilingual\nembedding\n$\\mathbf{q}=g(\\tilde{x})$",
        "Atlas Vector Search\ntop-$k$ clauses\n(cosine)",
    ]
    B1 = [box(ax, X[i], y1, bw, bh, t) for i, t in enumerate(r1)]
    for a, b in zip(B1, B1[1:]):
        path(ax, [(a["r"], a["cy"]), (b["l"], b["cy"])])

    # Row 2 flows right-to-left, returning the answer to the citizen
    r2 = {
        5: "Eligibility engine\nMet / Not Met /\nInsufficient",
        4: "Gradient-boosted\nranking\n+ TreeSHAP",
        3: "Grounded LLM\ngeneration\n(evidence only)",
        2: "Citation\nverification\n($\\mathrm{cite}\\subseteq E$)",
        1: "Response composer\n(schemes, criteria,\ndocuments, links)",
        0: "Answer to citizen\nin query language",
    }
    B2 = {i: box(ax, X[i], y2, bw, bh, t, fill=SHADE if i == 5 else "white") for i, t in r2.items()}
    for i in range(5, 0, -1):
        path(ax, [(B2[i]["l"], B2[i]["cy"]), (B2[i - 1]["r"], B2[i - 1]["cy"])])
    # retrieval -> eligibility
    path(ax, [(B1[5]["cx"], B1[5]["b"]), (B2[5]["cx"], B2[5]["t"])],
         label="evidence $E$, attributes $A$", lpos=(B1[5]["cx"] - 0.02, (B1[5]["b"] + B2[5]["t"]) / 2 + 0.02))

    # Data store spanning rows A and B
    db = box(ax, X[6] + 0.02, y2 - 0.05, bw - 0.02, (y1 + bh) - (y2 - 0.05),
             "MongoDB Atlas\n\nscheme records\nclause text\nstructured rules\nclause embeddings\n(HNSW index)\n\nusers, sessions\nappend-only\naudit log",
             fs=6.0, fill="white", ls=(0, (3, 2)))
    path(ax, [(B1[5]["r"], B1[5]["cy"]), (db["l"], B1[5]["cy"])], dashed=True, both=True)
    path(ax, [(db["l"], B2[5]["cy"]), (B2[5]["r"], B2[5]["cy"])], dashed=True, label="rules $R_s$",
         lpos=((db["l"] + B2[5]["r"]) / 2 + 0.01, B2[5]["t"] + 0.07), lfs=5.0)

    r3 = [
        "Certificate upload\n(PDF / image)",
        "Pre-processing\nPyMuPDF, OpenCV",
        "OCR\nPaddleOCR /\nTesseract",
        "Field extraction\nwith confidence $c_f$",
        "Rule-based\ncross-validation",
        "Explainable risk\nscoring $\\rho$",
        "Human review\nqueue (if $\\rho\\geq\\theta$)",
    ]
    B3 = [box(ax, X[i], y3, bw, bh, t, fill=SHADE if i in (4, 5) else "white") for i, t in enumerate(r3)]
    for a, b in zip(B3, B3[1:]):
        path(ax, [(a["r"], a["cy"]), (b["l"], b["cy"])])

    gap_hi, gap_lo = y2 - 0.25, y2 - 0.37
    # same rule objects drive validation (cross-validation <-> eligibility)
    xv = B3[4]["cx"]
    path(ax, [(xv, B3[4]["t"]), (xv, gap_lo), (B2[5]["cx"] - 0.12, gap_lo), (B2[5]["cx"] - 0.12, B2[5]["b"])],
         dashed=True, both=True, label="same rule objects", lpos=(xv + 0.42, gap_lo), lfs=5.2)
    # risk indicator into the generator
    xr = B3[5]["cx"] + 0.15
    path(ax, [(xr, B3[5]["t"]), (xr, gap_hi), (B2[3]["cx"], gap_hi), (B2[3]["cx"], B2[3]["b"])],
         label="risk indicator + contributing signals", lpos=(B2[3]["cx"] + 0.95, gap_hi), lfs=5.2)
    save(fig, "fig1_architecture")


# ---------------------------------------------------------------- Figure 2
def fig2():
    W, H = 3.5, 4.9
    fig, ax = new_fig(W, H)
    # online path (left column) and offline ingestion (right column)
    band(ax, 0.03, 0.05, 2.12, H - 0.10, "Online query path")
    band(ax, 2.22, 1.80, 1.25, 3.05, "Offline ingestion")

    bw, bh, xl = 1.92, 0.36, 0.13
    # language inputs
    lw_ = 0.6
    ins = ["English\n(Latin)", "Hindi\n(Devanagari)", "Punjabi\n(Gurmukhi)"]
    yin = H - 0.62
    I = [box(ax, xl + i * (lw_ + 0.06), yin, lw_, 0.36, t, fs=5.8) for i, t in enumerate(ins)]
    steps = [
        "Script identification\n(Unicode blocks; mixed / romanised input)",
        "Script-aware normalisation\n(NFC, nukta, anusvara, digits, danda)",
        "Multilingual encoder $g(\\cdot)$\n(e.g. MuRIL, LaBSE, mE5 family)",
        "Atlas \\$vectorSearch: cosine, HNSW,\nmetadata pre-filter (state, level)",
        "Evidence selection: dedupe, per-scheme\ncap, token budget $B$ $\\rightarrow E$",
        "Grounded LLM generation\n(evidence-only prompt, query language)",
        "Citation verification\n(each claim cites a clause in $E$)",
    ]
    ys = [yin - 0.50 - i * 0.49 for i in range(len(steps))]
    S = [box(ax, xl, y, bw, bh, t, fs=5.9, fill=SHADE if i in (1, 2) else "white") for i, (t, y) in enumerate(zip(steps, ys))]
    for b in I:
        path(ax, [(b["cx"], b["b"]), (b["cx"], S[0]["t"])])
    for a, b in zip(S, S[1:]):
        path(ax, [(a["cx"], a["b"]), (b["cx"], b["t"])])
    out = box(ax, xl, S[-1]["b"] - 0.46, bw, 0.32, "Answer + clause citations + official URLs", fs=5.9, bold=True)
    path(ax, [(S[-1]["cx"], S[-1]["b"]), (out["cx"], out["t"])])

    # offline column
    xo, ow = 2.30, 1.10
    off = [
        "Scheme notifications,\nguidelines, portals",
        "Parse PDF / HTML;\nclause segmentation",
        "Rule extraction +\nexpert review",
        "Same normalisation\nand encoder $g(\\cdot)$\nas the online path",
        "Clause vectors $\\mathbf{c}_i$\nin MongoDB Atlas",
    ]
    oy = [H - 0.62 - i * 0.58 for i in range(len(off))]
    O = [box(ax, xo, y, ow, 0.40, t, fs=5.6, fill=SHADE if i == 3 else "white") for i, (t, y) in enumerate(zip(off, oy))]
    for a, b in zip(O, O[1:]):
        path(ax, [(a["cx"], a["b"]), (b["cx"], b["t"])])
    # index feeds vector search
    vs = S[3]
    gx = 2.19
    path(ax, [(O[-1]["l"], O[-1]["cy"]), (gx, O[-1]["cy"]), (gx, vs["cy"]), (vs["r"], vs["cy"])], dashed=True)
    ax.text(O[-1]["cx"], O[-1]["b"] - 0.12, r"index used by \$vectorSearch", fontsize=5.2, ha="center", va="center", style="italic")
    # shared encoder annotation
    gx2 = 2.205
    path(ax, [(O[3]["l"], O[3]["cy"]), (gx2, O[3]["cy"]), (gx2, S[2]["cy"]), (S[2]["r"], S[2]["cy"])], dashed=True, head=False)

    # side note in the free space under the offline column
    ax.text(2.85, 1.15, "Retrieval is performed\nin the language of the\nquery; no translation\nstep is required.",
            fontsize=5.6, ha="center", va="center", style="italic")
    save(fig, "fig2_multilingual_rag")


# ---------------------------------------------------------------- Figure 3
def fig3():
    W, H = 3.5, 3.95
    fig, ax = new_fig(W, H)
    ax.text(0.08, H - 0.12, "Citizen attributes $A$: state = Punjab, age = 64; income and pension status not stated",
            fontsize=5.7, ha="left", va="top", style="italic")
    rules = [
        ("$r_1$: residence_state = Punjab", "Met", "white"),
        ("$r_2$: age $\\geq$ 60", "Met", "white"),
        ("$r_3$: annual_income $\\leq$ 2,00,000", "Insufficient", SHADE),
        ("$r_4$: receives_govt_pension = false", "Insufficient", SHADE),
    ]
    y0, step = H - 0.62, 0.46
    for i, (r, o, fill) in enumerate(rules):
        y = y0 - i * step
        a = box(ax, 0.08, y, 1.42, 0.32, r, fs=5.7, round_=False)
        e = box(ax, 1.68, y, 0.50, 0.32, "$f(r_{%d},A)$" % (i + 1), fs=5.9)
        o_ = box(ax, 2.36, y, 0.66, 0.32, o, fs=5.9, fill=fill, bold=(o != "Met"))
        path(ax, [(a["r"], a["cy"]), (e["l"], e["cy"])])
        path(ax, [(e["r"], e["cy"]), (o_["l"], o_["cy"])])
        last = o_
        if i == 0:
            first = o_
    # aggregation bracket
    xb = 3.10
    ax.plot([xb, xb + 0.08, xb + 0.08, xb], [first["cy"], first["cy"], last["cy"], last["cy"]], color="black", lw=ALW)
    agg_y = last["b"] - 0.62
    agg = box(ax, 1.68, agg_y, 1.34, 0.40, "Kleene conjunction\n$\\mathcal{E}(s,A)=\\mathrm{min}_j\\, f(r_j,A)$", fs=5.9)
    path(ax, [(xb + 0.08, (first["cy"] + last["cy"]) / 2), (xb + 0.20, (first["cy"] + last["cy"]) / 2),
              (xb + 0.20, agg["cy"]), (agg["r"], agg["cy"])])
    # outcomes
    oy = agg_y - 0.68
    outs = [("Likely eligible\n(all Met)", "white", False),
            ("Not eligible\n(any Not Met)", "white", False),
            ("Needs more\ninformation", SHADE, True)]
    xs = [1.62, 2.24, 2.86]
    for (t, f, b_), x in zip(outs, xs):
        ob = box(ax, x - 0.02, oy, 0.58, 0.40, t, fs=5.5, fill=f, bold=b_)
        path(ax, [(agg["cx"], agg["b"]), (agg["cx"], agg["b"] - 0.13), (ob["cx"], agg["b"] - 0.13), (ob["cx"], ob["t"])],
             head=True)
    ax.text(2.43, oy - 0.14, "missing: {annual_income, receives_govt_pension}", fontsize=5.5,
            ha="center", va="top", style="italic")

    # Kleene AND truth table
    tx, ty, c = 0.12, 0.42, 0.26
    labels = ["T", "U", "F"]
    ax.text(tx + 2 * c, ty + 4 * c + 0.07, "Strong Kleene AND", fontsize=5.8, ha="center", va="bottom")
    tbl = {("T", "T"): "T", ("T", "U"): "U", ("T", "F"): "F",
           ("U", "T"): "U", ("U", "U"): "U", ("U", "F"): "F",
           ("F", "T"): "F", ("F", "U"): "F", ("F", "F"): "F"}
    for i in range(4):
        for j in range(4):
            x, y = tx + j * c, ty + (3 - i) * c
            if i == 0 and j == 0:
                txt, fill = "$\\wedge$", SHADE
            elif i == 0:
                txt, fill = labels[j - 1], SHADE
            elif j == 0:
                txt, fill = labels[i - 1], SHADE
            else:
                txt, fill = tbl[(labels[i - 1], labels[j - 1])], "white"
            ax.add_patch(Rectangle((x, y), c, c, lw=0.5, ec="black", fc=fill, zorder=3))
            ax.text(x + c / 2, y + c / 2, txt, fontsize=6, ha="center", va="center", zorder=4)
    ax.text(tx + 2 * c, ty - 0.08, "T = Met, U = Insufficient,\nF = Not Met", fontsize=5.4, ha="center", va="top")
    save(fig, "fig3_three_valued_eligibility")


# ---------------------------------------------------------------- Figure 5 (document validation)
def fig4():
    W, H = 3.5, 4.85
    fig, ax = new_fig(W, H)
    bw, xl = 2.2, 0.65
    seq = [
        ("Certificate upload (PDF or image), consent recorded", "white"),
        ("Pre-processing: PyMuPDF text layer / rasterise;\nOpenCV deskew, denoise, binarise, contrast", "white"),
        ("OCR (PaddleOCR or Tesseract):\ntokens, bounding boxes, confidences $p_t$", "white"),
        ("Field extraction: name, income, year, authority,\ncertificate no.; field confidence $c_f$", "white"),
        ("Citizen confirms or corrects extracted fields", "white"),
    ]
    y = H - 0.08
    prev = None
    B = []
    for t, f in seq:
        h = 0.26 if "\n" not in t else 0.36
        b = box(ax, xl, y - h, bw, h, t, fs=5.8, fill=f)
        if prev:
            path(ax, [(prev["cx"], prev["b"]), (b["cx"], b["t"])])
        prev, y = b, y - h - 0.16
        B.append(b)
    # three signal families
    sw, sh, sy = 1.05, 0.62, y - 0.62
    sig = [
        "Consistency signals\n(rule cross-check\n$v\\leq\\tau$, stated vs.\nextracted, validity)",
        "Visual anomaly\nsignals (font, spacing,\nalignment,\ncompression)",
        "Extraction-quality\nsignals (low $c_f$,\nmissing mandatory\nfields)",
    ]
    xs = [0.08, 1.225, 2.37]
    S = [box(ax, x, sy, sw, sh, t, fs=5.5, fill=SHADE if i == 0 else "white") for i, (t, x) in enumerate(zip(sig, xs))]
    split_y = prev["b"] - 0.08
    ax.plot([prev["cx"], prev["cx"]], [prev["b"], split_y], color="black", lw=ALW)
    for s in S:
        path(ax, [(prev["cx"], split_y), (s["cx"], split_y), (s["cx"], s["t"])])
    agg = box(ax, xl, sy - 0.62, bw, 0.38,
              "Risk aggregation $\\rho=\\Sigma_k\\, w_k s_k$ with per-signal\ncontributions (an indicator, not a forgery verdict)",
              fs=5.7, bold=False, fill=SHADE)
    join_y = sy - 0.10
    for s in S:
        path(ax, [(s["cx"], s["b"]), (s["cx"], join_y), (agg["cx"], join_y)], head=False)
    path(ax, [(agg["cx"], join_y), (agg["cx"], agg["t"])])
    dec = box(ax, xl + 0.45, agg["b"] - 0.48, bw - 0.9, 0.30, "$\\rho\\geq\\theta$ or critical signal?", fs=5.8)
    path(ax, [(agg["cx"], agg["b"]), (dec["cx"], dec["t"])])
    hr = box(ax, 0.08, dec["b"] - 0.55, 1.45, 0.36, "Yes: route to authorised\nhuman reviewer (no auto-reject)", fs=5.6, bold=True)
    ok = box(ax, 1.97, dec["b"] - 0.55, 1.45, 0.36, "No: continue advisory flow,\nshow signals to citizen", fs=5.6)
    path(ax, [(dec["l"], dec["cy"]), (hr["cx"], dec["cy"]), (hr["cx"], hr["t"])])
    path(ax, [(dec["r"], dec["cy"]), (ok["cx"], dec["cy"]), (ok["cx"], ok["t"])])
    save(fig, "fig5_document_validation")


# ---------------------------------------------------------------- Figure 5
def fig5():
    W, H = 3.5, 3.3
    fig, ax = new_fig(W, H)
    band(ax, 2.30, H - 2.72, 1.17, 2.66, "Offline training")
    bw, xl = 2.05, 0.10
    on = [
        ("Candidate schemes $\\mathcal{C}(q)$ from retrieval\nwith eligibility results $\\mathcal{E}(s,A)$", "white"),
        ("Feature construction $\\mathbf{x}_s$: similarity, Met /\nNot Met / Insufficient fractions, missing\ncount, target-group match, level, benefit\ntype, recency $e^{-\\Delta t_s/\\tau}$", SHADE),
        ("Gradient-boosted ranker\n$\\hat{y}_s=\\Sigma_m\\, f_m(\\mathbf{x}_s)$ (LambdaMART objective)", SHADE),
        ("Ordered list, eligibility status shown\nnext to every scheme", "white"),
        ("TreeSHAP attributions $\\phi_{s,i}$\n$\\rightarrow$ “why this scheme” explanation", "white"),
    ]
    y, prev, B = H - 0.12, None, []
    for t, f in on:
        n = t.count("\n") + 1
        h = 0.14 + 0.115 * n
        b = box(ax, xl, y - h, bw, h, t, fs=5.7, fill=f)
        if prev:
            path(ax, [(prev["cx"], prev["b"]), (b["cx"], b["t"])])
        prev, y = b, y - h - 0.17
        B.append(b)
    off = [
        "Synthetic citizen\nscenarios",
        "Expert graded\nrelevance labels\n(0 to 3)",
        "Train with\nregularised\nobjective; tune",
        "Versioned model\n+ feature schema",
    ]
    oy = H - 0.42
    O = []
    for t in off:
        b = box(ax, 2.38, oy - 0.40, 1.02, 0.40, t, fs=5.6)
        if O:
            path(ax, [(O[-1]["cx"], O[-1]["b"]), (b["cx"], b["t"])])
        O.append(b)
        oy -= 0.60
    path(ax, [(O[-1]["l"], O[-1]["cy"]), (B[2]["r"] + 0.06, O[-1]["cy"]), (B[2]["r"] + 0.06, B[2]["cy"]), (B[2]["r"], B[2]["cy"])],
         dashed=True, label="deploy", lpos=(B[2]["r"] + 0.13, (O[-1]["cy"] + B[2]["cy"]) / 2 + 0.07), lfs=5.2)
    ax.text(2.86, 0.30, "No interaction history is\nrequired: features come from\nthe current conversation\n(cold-start setting).",
            fontsize=5.6, ha="center", va="center", style="italic")
    save(fig, "fig4_recommendation")


if __name__ == "__main__":
    fig1(); fig2(); fig3(); fig4(); fig5()
