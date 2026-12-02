# BharatGov Intelligence — IEEE Paper Project

```
BharatGov_Research_Paper/
├── paper.pdf                     Compiled IEEEtran paper (Tectonic/XeTeX, 8 pages)
├── main.tex                      IEEEtran conference source (single source of truth)
├── references.bib                Bibliography (46 entries, verification notes inline)
├── references_ieee.txt           Same bibliography, IEEE-formatted plain text, in citation order
├── algorithms/                   Algorithms 1–4 (algpseudocode), included by main.tex
├── figures/                      Figs. 1–5 as PDF (LaTeX), SVG (editable vector), PNG 600 dpi (DOCX)
│   └── make_figures.py           Regenerates all figures
├── paper.docx                    Editable Word version, generated from main.tex
├── paper_preview_from_docx.pdf   Word-rendered preview of paper.docx (NOT the IEEEtran PDF)
├── originality_audit.md          Originality, claim and reference audit
├── author_verification.md        Items the authors must confirm before submission
└── tools/
    ├── check_consistency.py      Static check: cites, labels, figures, environments
    ├── originality_metrics.py    Local overlap/style measurements (not a Turnitin score)
    ├── build_docx.py             main.tex -> paper.docx (pandoc + python-docx)
    └── docx_to_pdf.ps1           paper.docx -> preview PDF via Microsoft Word
```

## Build the submission PDF

On Overleaf: upload the folder and set the compiler to pdfLaTeX. IEEEtran is built in.

Locally, with TeX Live or MiKTeX:

```bash
latexmk -pdf main.tex
```

Or with Tectonic, which produced the included `paper.pdf`:

```bash
tectonic main.tex
```

## Rebuild the other outputs

```bash
python figures/make_figures.py
python tools/check_consistency.py
python tools/build_docx.py
powershell -ExecutionPolicy Bypass -File tools/docx_to_pdf.ps1
```

`build_docx.py` needs `pip install pypandoc_binary python-docx`.
