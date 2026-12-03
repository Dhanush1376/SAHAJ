# Test report

Date of last run: 2026-12-01. Machine: Windows 11, Python 3.13, Node 22, dev database adapter (mongomock), cached
Hugging Face models, PaddleOCR installed.

> **These are software tests, not an evaluation.** They check that the implementation behaves as specified. They do
> **not** measure retrieval quality, eligibility accuracy, ranking quality, OCR accuracy or usability. The paper's
> evaluation plan (Sec. VII, Table "Evaluation Plan (Proposed; No Results Yet)") has **not** been carried out, and no
> metric values are reported anywhere in this repository.

## Automated results

| Suite | Command | Result |
|---|---|---|
| Backend (pytest) | `python -m pytest -q` | **108 passed**, 0 failed (≈ 4 min) |
| Front end (Vitest + Testing Library) | `npx vitest run` | **24 passed**, 0 failed |
| Front-end type check | `npx tsc --noEmit -p .` | no errors |
| Front-end production build | `npm run build` | OK (JS 451 kB / 133 kB gzip, CSS 33 kB) |

### Backend coverage by file

| File | Tests | What it checks |
|---|---|---|
| `test_eligibility.py` | 38 | Kleene connectives and truth tables; operators; missing or low-confidence → `U` (never imputed); wrong type → `U`; per-rule γ can only raise; the paper's Table III worked example; OR groups; trace provenance; unapproved rules ignored; determinism; **Proposition 1** by Hypothesis property test and exhaustive small-domain check; a correction is not an extension |
| `test_language_retrieval.py` | 36 | Script identification, romanised detection, normalisation (NFC, nukta, anusvara, digits, danda) and idempotence; income units; query understanding; sensitive attributes never inferred; evidence selection (sort, dedup, per-scheme cap, budget); Atlas filter operators; state filter; parallel en/hi/pa queries retrieve the same scheme; answer-language preference; Telugu script, digits and query understanding; Telugu seed clauses are parallel to English, keep every ₹ figure and leave the rules unchanged; "I am 67" read as age only at the end of a clause |
| `test_ranking_docs_audit.py` | 15 | Ranking features match Table II; SHAP-sign explanations; explicit untrained mode; LambdaMART training and TreeSHAP additivity; expert-label validation; citation check (non-empty citations ⊆ E and NLI ≥ η); unverified facts dropped; field confidence (geometric mean with pattern gate); relative deviation example; text-layer extraction avoids OCR; bounded risk with shares and the disclaimer; seeded inconsistencies raise the expected signals; tolerance; scanned-image OCR; audit chain is append-only and tamper-evident |
| `test_api_integration_security.py` | 19 | End-to-end search; follow-up extension and correction; query facts never override stated values; ad-hoc evaluation; scheme detail; ingested rules non-authoritative until approved; ingestion fetch limited to official HTTPS; document flow → review → eligibility; corrections logged; upload needs auth, consent and a valid file; citizen data isolation; RBAC; token handling; rate limiting; input validation and headers; no sensitive data in audit; profile deletion; evaluation suites run; prototype checks C1–C7 |

### Front-end coverage

`src/test/components.test.tsx`: status pill (words + icon, localised); condition list (unknown, own answer, low
confidence, no rules, no internal ids); question card (tap-to-advance with progress, numeric validation, sensitive
note); reviewer assessment view; source link; English plural wording; confirm sheet focuses Cancel first.

`src/test/pages.test.tsx`: shell (demo strip, 4-item bottom navigation, footer disclaimers); onboarding skip;
citizen blocked from `/admin`; Discover (cited answer, sources, left-out note, no ids or percentages, one follow-up
question that changes the status); Discover error with retry; `/check` sends only the answered attribute and shows
results; Documents (sign-in gate, consent, upload choices, verbatim disclaimer).

`src/test/i18n.test.ts`: Telugu is offered and flagged unreviewed; the Telugu dictionary has exactly the English keys
and keeps every `{placeholder}`; option labels exist.

## Manual browser testing (real backend, in-app browser)

Done against `run_dev.py` + `npm run dev` with demo accounts and synthetic certificates.

| Flow | Observed |
|---|---|
| Onboarding → landing | 4 steps, skip works, shown once |
| `/check` | One question at a time; long lists use a dropdown; skipping disability stops the follow-up percentage question; results grouped "meet / need more information / don't meet" |
| Scheme detail | Seven sections; conditions reflect the person's answers; sticky "Answer n more question(s)" call to action |
| Discover (Punjabi query) | Age and state understood; cited Gurmukhi answer; statuses in plain words |
| Discover (Telugu query, Telugu UI) | Age 67 and Punjab understood; cited Telugu answer; Telugu scheme names; address bar shows only `/discover` |
| Documents | Consent → drop a synthetic PDF → upload progress → confirm step with readable labels → correcting a value → plain outcome and profile update; a tampered-font sample gives the plain note "Parts of the document look different…" with no score; delete via confirm sheet with toast |
| My schemes, Profile | Continue card, latest results, certificates; editing age in the bottom sheet saves with a toast; activity record in plain words |
| Staff | Reviewer queue and item detail (ρ, weights, shares, disclaimer); admin overview shows dev adapters and audit-chain verification |
| Responsive | No horizontal overflow at 320, 768 and 1920 px on all citizen pages (en and pa). At 320 px the emulator's 12 px desktop scrollbar widens the fixed bottom bar; phones use overlay scrollbars |
| Accessibility checks (scripted) | Every button and link has a name; every input has a label; one `h1` per page and no skipped heading levels (two skips found and fixed); no duplicate ids; `lang` follows the chosen language. Text colour pairs meet WCAG AA (lowest 4.69:1) |

## Not tested / known gaps

- **Docker Compose and Atlas.** Docker is not installed here; the Atlas code path (`AtlasVectorIndex`) is covered
  by unit tests of the filter builder only, not against a live cluster.
- **Screen readers** (NVDA, TalkBack, VoiceOver) and a full manual keyboard-only pass were not done. The scripted
  checks above are not a WCAG audit.
- **Real devices.** Camera capture (`capture="environment"`) was not tried on a phone.
- **LLM providers.** `anthropic` and `openai-compatible` generation were not exercised (no keys used); the default
  extractive provider was.
- **Hindi, Punjabi and Telugu wording** has not been reviewed by native speakers.
- **Load, penetration and long-running retention-job tests** were not done.
