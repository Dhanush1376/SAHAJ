# Originality and Citation Audit

**Paper:** BharatGov Intelligence: A Retrieval-Grounded Framework for Government Scheme Discovery, Criterion-Level Eligibility Reasoning and Document Consistency Checking in English, Hindi and Punjabi
**Audit date:** 19 November 2026; updated 22 November 2026 for the 8-page revision
**Scope:** `main.tex`, `algorithms/*.tex`, `references.bib`, `figures/*`

---

## 1. Similarity score

**No Turnitin, iThenticate or Crossref Similarity Check score has been obtained.** None of these services was available in the preparation environment. Their scores depend on each service's private database (published papers, web pages, student submissions), so nobody can predict or guarantee a specific percentage without running the service. Before submission, run the PDF through the service your institution or the target conference uses (most IEEE conferences use Crossref Similarity Check), and review every highlighted passage. Standard technical phrases, equation definitions, the title, author names and reference-list entries usually match other documents. These matches are expected and acceptable.

### 1a. Local measurements, before and after the 22 Nov revision

`tools/originality_metrics.py` measures what *can* be checked locally. **These are not Turnitin-style similarity scores, and not AI-detector scores.**

| Measure | Before (13-page version) | After (8-page version) |
|---|---|---|
| Word 8-gram overlap with the authors' source report | 0.96 % | 0.85 % |
| Word 5-gram overlap with the source report | 3.15 % | 1.47 % |
| Longest run of words shared with the report | 28 (title + author names) | 28 (title + author names) |
| 6-gram internal repetition | 0.19 % | 0.35 % |
| Stock "LLM-style" words per 1,000 words (delve, leverage, crucial, seamless, furthermore, moreover, …) | 0.0 | 0.0 |
| Sentences opening with a connective adverb | 0 % | 0 % |
| Sentence-length variation (coefficient of variation) | 0.57 | 0.59 |
| Mean sentence length (words) | 23.9 | 21.9 |
| Body words (excluding equations, tables, algorithms) | 6,487 | 3,412 |
| 8-gram / 5-gram reuse of the previous version's text | — | 4.8 % / 11.4 % |

**What these measurements show:** the paper shares almost no running text with the source report. The only long shared run is the title and author list, which must stay. About 95% of the 8-word sequences in the revised version are new relative to the 13-page version.

**What these measurements do not show:** overlap with published literature, which only a commercial database can test. Nor do they predict any AI-detector result. AI detectors are statistically unreliable, and they produce false positives on careful, plain technical prose written by people. Many venues, including IEEE, ask authors to disclose AI assistance in the acknowledgments. A placeholder for this is in `main.tex`.

Rerun with: `python tools/originality_metrics.py main.tex "<path to source report .docx>" LABEL`

## 2. How the text was produced

| Aspect | Practice followed |
|---|---|
| Narrative | Every section was rewritten from scratch from the authors' report. No sentence was copied from published papers, websites or the cited works. |
| Paraphrase | Cited works are described by what they *do or report*, in new wording, not by restructuring their abstracts. Their abstracts were read only through search-result summaries, and no abstract sentence was reused. |
| Direct quotations | None. The paper contains no quoted text from external sources. |
| Terminology | Standard terms (retrieval-augmented generation, cosine similarity, strong Kleene logic, LambdaMART, Shapley value, character error rate, HNSW) are kept unchanged, as the brief requested. |
| Equations | Standard definitions (cosine similarity, nDCG, MRR, Recall@K, CER, Shapley value, XGBoost objective, LambdaMART gradient) carry citations to their sources. Equations specific to this framework (Eq. 5 evidence selection, Eq. 6 citation acceptance, Eqs. 7–10 eligibility, Eq. 16 field confidence, Eq. 17 discrepancy, Eqs. 18–19 risk and triage) and Proposition 1 were written for this paper. |
| Figures | All five figures are original, drawn programmatically for this paper (`figures/make_figures.py`). No external images, screenshots or AI-generated illustrations are used. |
| Worked example | The pension-type scheme in Table III and Fig. 3 is **hypothetical**, and the paper labels it as such. It does not describe a real scheme's criteria. |

## 3. Relationship to the authors' own report

The source report (`BharatGov Intelligence ... .docx`) is the authors' own unpublished work. The paper keeps its architecture, its four contributions, its objectives O1–O8, its prototype criteria C1–C7 and its evaluation ideas. All prose has been rewritten, and the technical content has been extended with:

* formal definitions of rules, profiles, the information order and Proposition 1 (stability of decided outcomes), with proof;
* CNF rule groups (disjunctions), evidence selection (Eq. 5), the citation acceptance test (Eq. 6), the LambdaMART objective and gradient, SHAP equations, field confidence, the discrepancy measure, and the triage rule;
* four algorithms in pseudocode;
* a worked eligibility example across three stages;
* an expanded evaluation protocol (datasets D1–D4, baselines, ablations, statistical reporting) and an evidence-status table.

If the report itself has been posted publicly (for example on a repository or a college portal), a similarity checker will match the shared objectives and table structures. Disclose this to the conference if its policy requires it.

## 4. Claim audit

| Claim type | Result |
|---|---|
| Accuracy / precision / recall / F1 / nDCG / CER values | **None reported.** Section VII states explicitly that no experiments have been conducted. |
| Training results | **None.** The ranker is described as "not yet trained" (Section V-D). |
| User-study results | **None.** |
| Benchmark comparisons | **None.** Baselines are listed only as part of the proposed protocol. |
| Experimental graphs | **None.** |
| Novelty | Phrased as integration and formalisation ("we found no description of a system that combines ..."), qualified by "based on the published descriptions available to us". There is no claim that no equivalent system exists. |
| Superiority | No claim that the framework outperforms any system. |
| Legal compliance | Explicitly disclaimed (Section VIII-A): the controls "are intended to support" DPDP Act obligations, and a legal review is required. |
| Document forgery | Framed throughout as a risk indicator for human review, not a forgery verdict. |
| Statements about cited works | Each was checked against the publication's abstract or listing (see Section 5). Table I entries are limited to what the accessible descriptions state, and its caption says so. |

## 5. Reference verification (original 20 references)

Status key: **V** = verified (title, authors, year and venue confirmed from the publisher, arXiv or ACL Anthology listing); **V\*** = verified with one detail flagged for author check; **R** = could not be located under the given title, so it was replaced with a verified publication covering the same point; **M** = merged into another entry.

| # in report | Title as supplied | Status | Resolution / key in `references.bib` |
|---|---|---|---|
| 1 | A survey on retrieval-augmented text generation | V | `li2022survey`: Li, Su, Cai, Wang, Liu, arXiv:2202.01110 (2022) |
| 2 | RAG for LLMs: a survey | V | `gao2023rag`: Gao et al., arXiv:2312.10997 (2023) |
| 3 | A survey on RAG text generation for LLMs | V | `huang2024survey`: Huang & Huang, arXiv:2404.10981 (2024). The v2 title reads "The Survey of ..." |
| 4 | A survey on knowledge-oriented RAG | V\* | `cheng2025korag`: Cheng et al., arXiv:2503.10677 (2025). A journal version (ACM TOIS, DOI 10.1145/3833415) was indicated by one indexing site only and is unconfirmed. |
| 5 | AI-powered rules as code | V | `kennan2025rac`: Kennan, Garcia Guevara, Goodman; Beeck Center / DBN / MDI, Georgetown, Mar. 2025 |
| 6 | AI-based government scheme recommender system for personalized welfare assistance | **R** | Not found. Replaced by `rajpoot2025scheme`: Rajpoot, Thakur, Kumar, "Government Schemes AI Recommendation System", Preprints.org 202504.1697 (2025, **not peer reviewed**). |
| 7 | AI enabled system for simplified access to government schemes | **R** (removed) | Not found. The statement it supported ("a gap between personalisation and eligibility") is now made by the authors' own comparison in Table I, so no replacement citation is needed. |
| 8 | SchemeBot | V\* | `mali2024schemebot`: IJRASET 12(XI), Nov. 2024, DOI 10.22214/ijraset.2024.65531. The author list comes from the publication certificate and should be checked against the paper. |
| 9 | Scheme Setu | V | `venugopal2024schemesetu`: IRE Journals 7(7), pp. 119–125, Jan. 2024 |
| 10 | Need of RAG for conversational government-scheme systems | **R** | Not found. Replaced by `morande2024itu`: Morande, Sogani, Shah, ITU Kaleidoscope 2024 (New Delhi), on GenAI and RAG for citizen-centric governance. The IEEE Xplore DOI has not been confirmed. |
| 11 | AI-based document forgery detection using OCR and CNN | **M** | No paper with this exact title was found. The OCR + CNN combination it supported is described by the paper in row 12, so the two are cited as `sirajudeen2020forgery`. |
| 12 | Forgery document detection using cognitive techniques | V\* | `sirajudeen2020forgery`: Sirajudeen & Anitha, J. Intell. Fuzzy Syst. 39(6), 2020, DOI 10.3233/JIFS-189128. Page range differs between sources (8043–8055 vs 8057–8068). |
| 13 | Image generation and learning strategy for deep document forgery detection | V | `okamoto2023forgery`: Okamoto et al., arXiv:2311.03650 (2023). Co-authors are given as "et al." because the full list was not confirmed. |
| 14 | OCR graph features for manipulation detection in documents | V\* | `james2020ocrgraph`: arXiv:2009.05158 (2020). The first author is listed as "Hailey James" in some sources and "Hailey Joren" in others. |
| 15 | From forgeries to foundation models | V | `das2026forgeries`: Das, C, Ramachandra, arXiv:2607.01442 (Jul. 2026) |
| 16 | Survey of DL approaches for OCR and document understanding | V | `subramani2020ocr`: Subramani, Matton, Greaves, Lam, arXiv:2011.13534; ML-RSA @ NeurIPS 2020 |
| 17 | MuRIL | V | `khanuja2021muril`: Khanuja et al. (14 authors), arXiv:2103.10730 (2021) |
| 18 | Multilingual tokenization through the lens of Indian languages | V\* | `karthika2025tokenization`: arXiv:2506.17789 (2025). Listed as Findings of ACL 2026 in the ACL Anthology, possibly with a different author order; cite the Anthology version once confirmed. |
| 19 | Deep learning based recommender system survey | V | `zhang2019deeprec`: ACM CSUR 52(1), 2019, DOI 10.1145/3285029 |
| 20 | A survey on session-based recommender systems | V | `wang2021session`: ACM CSUR 54(7), 2021, DOI 10.1145/3465401 |

## 6. Added references (26)

These were added because the expanded technical content needs a source for each established method. Entries marked "web-verified" were confirmed against arXiv, the ACL Anthology or a publisher listing during preparation. Entries marked "bibliographic knowledge" are well-known publications whose details were taken from standard bibliographic records but **not re-checked online in this session**. The authors should spot-check their page numbers and DOIs.

| Key | Supports | Check status |
|---|---|---|
| `lewis2020rag` | Original RAG formulation | bibliographic knowledge |
| `karpukhin2020dpr` | Dense passage retrieval | bibliographic knowledge |
| `ji2023hallucination` | LLM hallucination | bibliographic knowledge |
| `liu2024lost` | Position effects in long contexts | bibliographic knowledge |
| `es2024ragas` | RAG faithfulness evaluation | web-verified (ACL Anthology) |
| `robertson2009bm25` | BM25 baseline | bibliographic knowledge |
| `malkov2020hnsw` | HNSW index | bibliographic knowledge |
| `mongodb2026vs` | Atlas Vector Search behaviour | product documentation. **Confirm URL and access date.** The HNSW statement is based on MongoDB documentation as summarised by a search result. |
| `reimers2019sbert` | Sentence-BERT | bibliographic knowledge |
| `reimers2020multilingual` | Multilingual distillation | bibliographic knowledge |
| `feng2022labse` | LaBSE | web-verified (ACL Anthology) |
| `wang2024me5` | Multilingual E5 | web-verified (arXiv) |
| `kakwani2020indicnlp` | IndicNLPSuite | bibliographic knowledge |
| `doddapaneni2023indic` | IndicXTREME / IndicBERT v2 | web-verified (ACL Anthology) |
| `unicode2024uax15` | Unicode normalisation (NFC) | standard. **Confirm revision year.** |
| `chen2016xgboost` | XGBoost objective | bibliographic knowledge |
| `ke2017lightgbm` | LightGBM | bibliographic knowledge |
| `burges2010lambdamart` | LambdaMART | bibliographic knowledge |
| `jarvelin2002ndcg` | nDCG | bibliographic knowledge |
| `lundberg2017shap` | SHAP | bibliographic knowledge |
| `lundberg2020tree` | TreeSHAP | bibliographic knowledge |
| `cruz2017lbp` | LBP for document forgery | DOI web-verified. **Confirm pages.** |
| `smith2007tesseract` | Tesseract | bibliographic knowledge |
| `du2020ppocr` | PP-OCR (PaddleOCR) | bibliographic knowledge |
| `xu2020layoutlm` | LayoutLM | bibliographic knowledge |
| `kleene1952` | Strong Kleene three-valued logic | bibliographic knowledge |
| `dpdp2023`, `aadhaar2016` | Indian statutes | Act numbers and years from bibliographic knowledge. **Confirm gazette details.** |

## 7. Citation–bibliography consistency (automated)

`python tools/check_consistency.py` was run on the final source and reported:

* 35 distinct citation keys used in the text; 46 entries in `references.bib`; **0 missing**. Eleven entries were left uncited after the 8-page trim (`cheng2025korag`, `cruz2017lbp`, `doddapaneni2023indic`, `kakwani2020indicnlp`, `karpukhin2020dpr`, `li2022survey`, `okamoto2023forgery`, `reimers2019sbert`, `subramani2020ocr`, `wang2021session`, `xu2020layoutlm`). They stay in the .bib for a longer version; BibTeX prints only cited entries;
* 25 numbered equations, 5 figures, 4 tables and 4 algorithms. The 8-page revision folded the former technology-stack, risk-signal and evidence-status tables into the text;
* balanced braces and environments in `main.tex` and all algorithm files.

The DOCX build (`tools/build_docx.py`) numbers citations in order of first appearance, as `IEEEtran.bst` does, so reference numbers in the DOCX match those in the compiled LaTeX PDF.

## 8. Remaining actions for the authors

1. Run a formal similarity check on the compiled PDF.
2. Resolve every **V\*** item above and the "confirm" items in Section 6.
3. Read the full text of each cited paper (not only its abstract) and confirm that the sentence citing it is accurate. This applies especially to Table I.
4. Decide whether to keep the non-peer-reviewed preprint `rajpoot2025scheme`, or replace it with a peer-reviewed Indian scheme-recommender paper if one is found.
