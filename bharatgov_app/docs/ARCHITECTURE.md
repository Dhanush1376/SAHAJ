# Architecture

The system follows the three-lane architecture of the paper (Fig. "Architecture of BharatGov Intelligence").

```
            ┌──────────────── SAHAJ (React SPA) ─────────────────┐   ┌── Staff pages ──┐
            │ Home · Discover · Scheme · Check · Documents ·      │   │ /review /admin  │
            │ My schemes · Profile · Onboarding                   │   │ (role-gated)    │
            └───────────────┬─────────────────────────────────────┘   └───────┬─────────┘
                            │ JSON over HTTPS, bearer JWT                      │
┌───────────────────────────▼──────────────────────────────────────────────────▼──────────┐
│ FastAPI  app/main.py — security headers, rate limit, CORS, request-size limit            │
│                                                                                          │
│ Lane A  query_understanding → normalise (script id, Eq. 1) → embeddings (Eq. 2)          │
│         → db/vector ($vectorSearch, Eq. 3–4) → retrieval.select_evidence (Eq. 5)          │
│ Lane B  eligibility (Strong Kleene, Eq. 7–10, Alg. 2) → ranking (LambdaMART + TreeSHAP,    │
│         Eq. 11–15, Alg. 3) → generation (evidence-only) → nli citation check (Eq. 6)       │
│ Lane C  documents (text layer / OCR) → doc_risk (Eq. 16–19, Alg. 4) → review queue        │
│ Cross   audit (hash-chained, append-only) · security/auth (JWT, RBAC) · services/repo      │
└───────────────────────────┬──────────────────────────────────────────────────────────────┘
                            │
             MongoDB Atlas (clauses + vector index, schemes, rules, profiles, documents,
             reviews, audit_logs, ranking data)  — or the labelled mongomock dev adapter
```

## Backend modules (`backend/app`)

| Module | Responsibility |
|---|---|
| `core/normalise.py` | Script identification (Latin/Devanagari/Gurmukhi), Unicode normalisation, romanised expansion |
| `core/query_understanding.py` | Pattern-based extraction of profile facts from the query (age, income, state, occupation …); never overwrites what the person stated |
| `core/embeddings.py` | `intfloat/multilingual-e5-small` encoder; `hashing-dev` is a labelled offline test encoder |
| `db/vector.py` | `AtlasVectorIndex` (`$vectorSearch` with pre-filter Φ) and `DevExactVectorIndex` (exact cosine, dev only) |
| `core/retrieval.py` | Algorithm 1: top-k, evidence selection under token budget *B* and per-scheme cap *m*, answer-language preference |
| `core/generation.py` | Evidence-only answers: `extractive` (default, no LLM), optional Anthropic / OpenAI-compatible providers |
| `core/nli.py` | Citation verification with a multilingual NLI model; `lexical-proxy` is a labelled non-NLI fallback |
| `core/eligibility.py` | Strong Kleene logic, rule operators, CNF aggregation, missing-attribute set, information ordering |
| `core/ranking.py` | Ranking features, XGBoost `rank:ndcg` (LambdaMART) training, TreeSHAP explanations |
| `core/documents.py` | PDF text layer first; otherwise image clean-up + PaddleOCR/Tesseract; field extraction with pattern checks |
| `core/doc_risk.py` | Consistency, visual and extraction-quality signals, bounded risk ρ, per-signal shares, review routing |
| `core/audit.py` | Data-minimised, SHA-256 hash-chained audit records and chain verification |
| `services/*` | Advisory orchestration (search → understand → retrieve → evaluate → rank), ingestion and rule review, document service, repository |
| `security/*` | Password hashing, JWT access/refresh tokens, role checks, middleware |
| `evaluation/*` | Metric implementations and runners for the paper's evaluation plan (no results are claimed) |

## Front end (`frontend/src`)

SAHAJ is a mobile-first SPA. Citizen pages share one shell (`components/Shell.tsx`): top bar with language menu,
a demonstration-data strip, a four-item bottom navigation below 860 px (Home, Discover, My schemes, Profile) and a
top navigation above it. Staff pages (`/review`, `/admin`) use the same header but a separate, denser visual style
(`.staff`) and no bottom navigation.

| Area | Files | Notes |
|---|---|---|
| Design tokens, components, motion | `styles.css` | Palette, type scale, spacing; restrained keyframes; all motion disabled under `prefers-reduced-motion` (CSS and scripted scrolling) |
| Icons and logo | `components/Icon.tsx`, `components/Logo.tsx` | Own stroke icon set; no emoji, no government emblems |
| Localisation | `lib/i18n.tsx` | en / hi / pa dictionaries; `{var}` filling; English plural handling; `TRANSLATION_REVIEWED` flags |
| Answers store | `lib/answers.ts` | Session-scoped answers (`sessionStorage`), history, onboarding flag; shared by Discover, Check and scheme pages |
| Citizen building blocks | `components/citizen.tsx`, `components/QuestionCard.tsx` | Status pill (icon + words), condition list, scheme row, save button, one-question card |
| Overlays | `components/overlay.tsx` | Toasts, bottom sheet / dialog with focus trap, confirm sheet (focus starts on Cancel) |
| Pages | `pages/*.tsx` | Home (landing + onboarding), Discover, SchemeDetail, Check, Documents, MySchemes, Profile, Login, Review, Admin |

### Key UI rules and where they are enforced

- **The engine decides, the UI explains.** `/check` and scheme pages call `POST /api/eligibility/evaluate`; the UI
  only maps `T/F/U` to words (`st_*`, `crit_*` keys).
- **One question at a time.** `Check.tsx` picks the attribute needed by the most undecided schemes, asks sensitive
  ones last, never re-asks a skipped one, and stops asking for a scheme that can no longer be met because the person
  skipped a required answer. Decided schemes stop generating questions (Proposition 1).
- **No scores in the citizen view.** Document outcomes are plain sentences (`sig_*`, `ro_*`); ρ and weights appear only
  on the reviewer page together with the verbatim disclaimer.
- **Status never by colour alone.** Every status has an icon and words.
