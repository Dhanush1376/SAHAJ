# Author Verification Checklist

Items the authors must confirm, supply or decide before submission. Nothing in this list was invented to fill a gap: where information was missing, the paper either omits it or marks it as proposed.

## A. Missing experimental evidence (paper reports none)

The paper's Section VII is titled **"Experimental Evaluation Framework"** because no experiments have been run. The following would be needed before a "Results and Discussion" section can be added.

| # | Evidence needed | Dataset (Sec. VII-A) | Metrics |
|---|---|---|---|
| E1 | Retrieval quality per language, against BM25 and a translate-to-English pipeline | D1 | Recall@K, MRR, nDCG@K, ANN recall |
| E2 | Citation faithfulness with a human audit | D1 + generated answers | CF (Eq. 6), unsupported-claim rate |
| E3 | Cross-language parity | D1 parallel triples | Per-language R@K, gap, Jaccard J_K |
| E4 | Eligibility engine agreement with experts | D2 | Criterion-level and scheme-level agreement, missing-information detection rate |
| E5 | Ranker training and evaluation, with ablations | D3 | nDCG@K, P@K, SHAP stability |
| E6 | OCR and field extraction by image quality | D4 | Field exact match, CER, calibration of c_f |
| E7 | Risk triage, seen vs. unseen document types | D4 | P@b, FP/FN analysis |
| E8 | Usability study (requires ethics approval) | Participants | Task completion, clarity, language preference |
| E9 | Encoder choice (MuRIL-based vs. LaBSE vs. mE5 vs. multilingual SBERT) | D1 | As E1 |

Report bootstrap confidence intervals and inter-annotator agreement (Cohen's κ) for D1–D3.

## B. Prototype status (Table VI, "Demonstrated prototype functionality")

The source report lists prototype success criteria C1–C7 but does not say which have been demonstrated. **For each of C1–C7, state whether it has been demonstrated, and with what evidence (screenshot, log, video).** If any have been, the paper can say so qualitatively in Section VII; such demonstrations are not performance results.

| ID | Criterion | Demonstrated? (Y/N) | Evidence |
|---|---|---|---|
| C1 | End-to-end query with citation | | |
| C2 | Per-criterion eligibility display | | |
| C3 | Certificate field extraction | | |
| C4 | Seeded mismatch detected | | |
| C5 | Hindi/Punjabi comparable evidence | | |
| C6 | Risk score with factors and disclaimer | | |
| C7 | Retrievable audit entry | | |

## C. Implementation facts to confirm

1. **Corpus size and coverage:** number of central and Punjab schemes ingested, number of clauses, and the date range. The paper gives no numbers because the report gave none.
2. **Embedding model actually used** (if any has been chosen) and its dimension *d*.
3. **LLM used** for intent and entity extraction and for generation (provider, model, version). The paper deliberately keeps this generic.
4. **Atlas Vector Search configuration:** similarity metric, `numCandidates`, `limit` (k), and filter fields.
5. **OCR engine chosen** (PaddleOCR or Tesseract) and the language packs installed for Hindi and Punjabi.
6. **Default parameter values**, if any have been set: γ (confidence threshold), ε (mismatch tolerance), θ (review threshold), B (token budget), m (per-scheme cap), weights w_k. The paper presents these as symbols to be calibrated. Do not add values unless they come from calibration.
7. **Whether the rule-group (CNF/disjunction) representation** is implemented, or whether rules are currently a flat conjunction. The paper presents CNF groups as part of the design, generalising the report's flat list. If only flat conjunctions are implemented, add one sentence saying so.
8. **Citizen confirmation of OCR fields:** the report mentions the frontend showing extracted fields for confirmation. Confirm that this step precedes validation, as the paper states.

## D. Bibliographic items to confirm (details in `originality_audit.md`)

* `cheng2025korag`: journal version (ACM TOIS?) and DOI.
* `mali2024schemebot`: author list from the paper's first page.
* `morande2024itu`: IEEE Xplore DOI and page range.
* `sirajudeen2020forgery`: page range (8043–8055 vs 8057–8068).
* `cruz2017lbp`: page range.
* `james2020ocrgraph`: first author's surname (James vs Joren).
* `karthika2025tokenization`: ACL Findings 2026 version and its author order.
* `okamoto2023forgery`, `cheng2025korag`, `du2020ppocr`: full author lists (currently "et al.").
* `mongodb2026vs`, `unicode2024uax15`: URL, revision and access date.
* `dpdp2023`, `aadhaar2016`: gazette citation details.
* Every "bibliographic knowledge" entry in Section 6 of the audit: spot-check pages and DOIs.

## E. Replaced or removed original references

* Original **[6]**, **[7]**, **[10]** could not be found under the titles supplied. [6] and [10] were replaced with verified works; [7] was removed. If the authors have the original PDFs, restore them with full details.
* Original **[11]** was merged with [12] because no paper with that exact title was found.

## F. Front matter and administrative items

1. **Author details:** IEEE conferences usually require each author's e-mail and, often, ORCID. The report gives none. Add them to the `\IEEEauthorblockA` block in `main.tex`, or use one block per author if the venue requires it.
2. **Single-name author "Dhanush":** confirm that this is how the author's name should appear in IEEE Xplore metadata.
3. **Acknowledgment:** add mentor names and any funding (placeholder text is in `main.tex`).
4. **Target venue:** confirm the page limit. The compiled IEEEtran paper (`paper.pdf`) is 8 pages; the Word-rendered DOCX preview runs to 9 because Word lays text out more loosely (see G).
8. **AI-assistance disclosure:** many venues, including IEEE, require authors to disclose AI tools used in writing. A placeholder is in the Acknowledgment. If the limit is 6 or 8 pages, candidates for shortening are Table II (technology stack), the verbatim rule example and parts of Section VII-C.
5. **Figure numbering:** figures are numbered in order of first reference: Fig. 4 = recommendation workflow, Fig. 5 = document validation. This differs from the order in the original brief. To swap them, move Section V-E before V-D.
6. **Ethics approval:** needed before the usability study (E8) and before any genuine certificates are collected (D4).
7. **Copyright form / IEEE eCF:** completed at camera-ready stage.

## G. Compilation

* `paper.pdf` was compiled from `main.tex` with **Tectonic 0.15** (a XeTeX engine). It is **8 pages** including references, with no errors, no undefined citations or references, and no visible overfull boxes. Under XeTeX the preamble loads TeX Gyre Termes, Heros and Cursor (Times, Helvetica and Courier clones). Under pdfLaTeX (Overleaf) that block is skipped and IEEEtran's standard Times is used. Line breaks may then differ slightly, so re-check that the paper still ends on page 8.
* **What the 8-page trim removed:** the technology-stack table, the risk-signal table and the evidence-status table, all folded into the text; the verbatim JSON rule example; and 11 peripheral citations. Algorithms are now set in footnotesize, and Figs. 3–4 are at 92% of column width. If the venue allows 6 pages, the next cuts would be Algorithm 3 (it is short and could become prose) and Fig. 4.
* The previous 13-page version (source and PDF) is kept in `archive_13page/` for a journal or extended version.
* A static checker (`tools/check_consistency.py`) confirms that citations, labels, figures and environments are consistent.
* **Recompile with:** `latexmk -pdf main.tex`, or `tectonic main.tex`, or upload the folder to Overleaf (IEEEtran is built in).
* `paper_preview_from_docx.pdf` is a Word-rendered preview of `paper.docx`. It is **not** the IEEEtran PDF and should not be submitted.
