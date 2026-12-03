# Research mapping: paper → code

Paper: *BharatGov Intelligence* (`BharatGov_Research_Paper/main.tex`, algorithms in `algorithms/alg1–4.tex`).
Equation numbers follow the current `main.tex`: (1) normalisation through (25) P@b. Code comments use the same
numbers.

> **Honesty statement.** This prototype implements the methods. It does **not** evaluate them. No result in the
> paper's evaluation plan (Sec. VII) has been measured, and no accuracy, recall, MRR, nDCG, CER, P@b, agreement
> or usability figure exists for this system. All schemes are synthetic. Thresholds γ, η, θ and ε use the paper's
> example values and are **uncalibrated**. The ranking model, where trained, uses **synthetic heuristic labels**,
> not expert grades, and says so.

## Section by section

| Paper | What it specifies | Implementation | Status |
|---|---|---|---|
| III Problem formulation | Corpus with metadata, clauses, rules, documents, source URL; outputs (i)–(v); no imputation; outcomes trace to clauses; ρ never proof of fraud | `models/schemas.py`, `services/repo.py`, `services/advisory.py`; scheme pages show sources and the last-verified date | Implemented |
| IV Architecture | Three lanes on one Atlas store with HNSW vector index and metadata filters | `db/vector.py` (`$vectorSearch` + filter Φ); lanes as in [ARCHITECTURE.md](ARCHITECTURE.md) | Implemented; dev runs use a labelled exact-search adapter |
| V-A Query understanding | Script, language, facts from free text | `core/normalise.py`, `core/query_understanding.py` | Pattern-based; sensitive attributes are never inferred |
| V-B Multilingual RAG | Shared encoder, top-k, evidence under budget, evidence-only answer, citation check | `core/embeddings.py`, `core/retrieval.py`, `core/generation.py`, `core/nli.py` | Implemented |
| V-C Criterion-level eligibility | Per-rule Met / Not met / Insufficient, Strong Kleene, user-facing statuses with missing attributes and per-criterion trace | `core/eligibility.py`; SAHAJ `CriteriaList`, `StatusPill`, `/check` | Implemented (see wording note below) |
| V-D Personalised ranking | Table II features, GBDT LambdaMART, TreeSHAP "why", no interaction history | `core/ranking.py`, `services/ranking_service.py` | Implemented; XGBoost only (LightGBM not used) |
| V-E Document consistency | Text layer first, else OpenCV + PaddleOCR/Tesseract; label–value extraction; citizen confirmation; same rules as eligibility; stated-vs-certified; validity window; bounded risk; human review | `core/documents.py`, `core/doc_risk.py`, `services/document_service.py`; SAHAJ Documents page; reviewer page | Implemented |
| VI Formal model | Eqs. (1)–(19), Proposition 1 | See the equation table | Implemented |
| VII Evaluation framework | Metrics (20)–(25), baselines, datasets | `evaluation/metrics.py`, `evaluation/runner.py`, `evaluation/llm_baseline.py`, admin Evaluation tab | **Code only; no evaluation performed** |
| VIII Security, ethics, limitations | TLS, OAuth2/JWT, RBAC with reviewers limited to assigned files, encryption at rest, minimal attributes, no Aadhaar storage, deletion, append-only log, no compliance claim, advisory outputs | `security/*`, `core/audit.py`, document service; see [SECURITY.md](SECURITY.md) | Implemented in software; TLS and key management depend on deployment |

## Equations

| Eq. | Meaning | Code |
|---|---|---|
| (1) | Script-aware normalisation 𝒩σ(x) | `core/normalise.py: identify_script, normalise, prepare_query` |
| (2) | Shared, L2-normalised encoder g | `core/embeddings.py` (`intfloat/multilingual-e5-small`, `query:`/`passage:` prefixes) |
| (3) | Cosine similarity | `db/vector.py` (Atlas score (1+cos)/2 converted back to cos) |
| (4) | Top-k over filtered clauses 𝒞Φ | `AtlasVectorIndex.search`, `build_filter`; `numCandidates = 10·k` |
| (5) | Evidence: budget B, per-scheme cap m | `core/retrieval.py: select_evidence` (greedy, as Alg. 1); `|c|` = whitespace tokens |
| (6) | Citation check ok(a) | `core/generation.py: verify_sentence` + `core/nli.py` (η = 0.5) |
| (7) | Rule outcome f(r, A) with γ | `core/eligibility.py: evaluate_rule`, `_attr` |
| (8) | Kleene ∧ = min, ∨ = max | `K`, `k_and`, `k_or` |
| (9) | ℰ(s, A) = minₚ max over Gₚ | `evaluate_scheme`, `group_rules` |
| (10) | Missing set M(s, A) | `evaluate_scheme` → `missing_attributes` |
| (11) | GBDT score ŷ | `core/ranking.py: rank` (XGBoost) |
| (12) | Regularisation Ω (γ_T, λ) | training params in `train` |
| (13) | LambdaMART gradients | XGBoost `objective="rank:ndcg"` |
| (14)–(15) | Shapley values; additivity φ₀ + Σφ = ŷ | XGBoost `pred_contribs=True` (exact TreeSHAP); additivity tested |
| (16) | Field confidence c_f (pattern gate × geometric mean) | `core/documents.py` |
| (17) | Relative deviation δ, mismatch with ε, floor ν | `core/doc_risk.py: relative_deviation` |
| (18) | Risk ρ = Σ wₖsₖ and shares | `core/doc_risk.py: assess` (weights sum to 1, checked at start-up) |
| (19) | Review if ρ ≥ θ or a critical signal fires | `assess` (θ = 0.40; critical = rule_violation, out_of_validity_window) |
| (20)–(25) | R@K, MRR, nDCG@K, Jaccard@K, CER, P@b | `evaluation/metrics.py` (unit-tested; never reported) |

## Algorithms

| Algorithm | Lines | Code |
|---|---|---|
| **1 Multilingual retrieval** | 1–3 script, normalise, encode | `retrieval.query_vector` |
| | 4–5 vector search, sort | `get_vector_index().search` |
| | 6–12 greedy evidence with dedup, cap m, budget B | `select_evidence` (dedup uses clause–clause cosine ≥ 0.97) |
| **2 Criterion-level eligibility** | per group, per rule: U if absent or conf < γ (added to M), else T/F; trace with clause and URL; group = max; scheme = min | `evaluate_scheme`, `evaluate_rule`; trace entries carry rule version, clause id and source URL |
| **3 Personalised ranking** | Alg. 2 per candidate → features → ŷ → TreeSHAP → top-h "why" → sort | `services/advisory.py` → `ranking.features` / `rank` / `explain` (h = 3) |
| **4 Document consistency** | preprocess → OCR → fields + c_f → citizen confirm (logged) → same rules → δ → signals → ρ, shares → routing | `documents.process_file`, `extract_fields`; `document_service.confirm`; `doc_risk.assess` |

## Proposition 1 (stability of decided outcomes)

- **Code:** `info_leq` (information order U ⊑ T, U ⊑ F), `extends` (A ⪯ A′) and `classify_profile_change`
  (extension or correction) in `core/eligibility.py`.
- **Tests:** `test_proposition1_stability_property` (Hypothesis, random profiles and extensions) and
  `test_proposition1_exhaustive_small_domain` check f(r, A) ⊑ f(r, A′) and ℰ(s, A) ⊑ ℰ(s, A′).
  `test_correction_is_not_extension` checks that changing or removing a given value is classified as a correction (which triggers full re-evaluation), not an extension; `test_follow_up_extension_and_correction` exercises both through the API.
- **Product use:** `/check` and Discover stop asking questions for a scheme once it is decided. Follow-up answers
  that change an outcome are reported with a toast; per the proposition this can only happen to an undecided scheme
  or after a correction.

## Deviations and additions (documented)

1. **Answer-language preference (addition to Alg. 1).** When parallel clauses in several languages tie for the same
   content, the clause in the answer language is preferred while keeping its own similarity score
   (`_prefer_language`). This changes which language is cited, not which schemes are found.
2. **Development adapters.** Without Atlas, `DevExactVectorIndex` performs exact cosine search over the in-process
   mongomock store. It is labelled everywhere it appears and production refuses it. `hashing-dev` (encoder) and
   `lexical-proxy` (non-NLI citation check) exist for offline tests and are labelled too.
3. **Generation default.** The paper is vendor-neutral. The default provider is *extractive*: verbatim clause
   sentences, no LLM. LLM providers are optional and pass through the same citation check.
4. **Token length |c|** in Eq. (5) uses whitespace tokens, a documented approximation.
5. **Ranking labels.** No expert grades exist yet. The admin grading interface stores expert labels
   (`label_source="expert"`). A transparent heuristic can produce `synthetic-heuristic` labels so the pipeline can
   run; such models carry `synthetic_labels=True`, and the API and UI show "Ordering is illustrative." Only XGBoost is
   used (the paper also names LightGBM).
6. **Visual-anomaly signals** are implemented as layout irregularity of field boxes and an error-level-style
   recompression inconsistency for JPEGs. They are heuristics and are not validated detectors.
7. **Citizen-facing wording.** The paper's user statuses (*likely eligible / not eligible / needs more information*)
   appear in SAHAJ as *You meet the listed conditions / You don't meet one of the listed conditions / We need a little
   more information*. These are the same T/F/U values. The wording avoids implying an official decision. Staff
   pages keep the technical terms.
8. **Question selection (product addition).** The paper asks for missing attributes. SAHAJ asks one at a time:
   first the attribute needed by the most undecided schemes, sensitive attributes last. A scheme whose only unknown
   rules in some group were skipped by the person is not pursued further. This is a UI policy on top of Alg. 2 and
   does not change any outcome.
9. **Citizen view of document risk.** The paper's ρ and shares are shown only to reviewers. Citizens see plain
   sentences per signal and the routing, with no numbers. This is stricter than the paper's requirement that ρ never be
   shown as proof.
10. **Thresholds.** γ = 0.85, η = 0.5, θ = 0.40, ε = 0.10 and the risk weights are the paper's illustrative values and
    are configurable (`BG_*`). They await calibration data, as Sec. VIII says.
11. **Telugu (addition beyond the paper).** The paper covers English, Hindi and Punjabi. The app also accepts and
    answers in Telugu: script detection (U+0C00–U+0C7F) and Telugu digits in `normalise.py`, Telugu patterns in
    `query_understanding.py`, Telugu labels, reasons and messages, Telugu parallel clauses for the synthetic schemes
    (`seed/telugu.py`; rules stay on the English clause and are unchanged), and a Telugu UI (`i18n_te.ts`). The
    encoder is the same multilingual model. No retrieval or accuracy result is claimed for Telugu, and the
    translations are machine-assisted and unreviewed.

## Limitations carried over from the paper

Consistency is guaranteed with the *encoded* rules, not with the law. Discretionary criteria and cross-scheme
exceptions fall outside the CNF language. Grounding lowers but does not remove misstatement risk. Stale rules are
the main operational risk; schemes show their last-verified date, and application links appear only for verified
HTTPS sources.
