# SAHAJ — Government benefits, made simple

SAHAJ is the citizen-facing product built on **BharatGov Intelligence**, the research prototype described in
`../BharatGov_Research_Paper/main.tex` ("multilingual, explainable scheme discovery and eligibility").

> **Research prototype.** Every scheme shipped with the app is *Synthetic demonstration data — not an official
> government scheme.* SAHAJ is not a government website and is not affiliated with any government body.
> **Nothing in this repository has been empirically evaluated**; no accuracy, recall, nDCG, OCR or usability
> figures are claimed anywhere.

## What it does

| For citizens (SAHAJ) | For staff (separate professional interface) |
|---|---|
| Describe a need in English, Hindi, Punjabi or Telugu; get an answer built only from cited scheme text | **Reviewer**: priority-ordered review queue for certificates, with the per-signal breakdown |
| One-question-at-a-time eligibility check; a deterministic engine decides, never an LLM | **Admin**: source ingestion, rule review/approval, scheme verification, ranking labels and training, evaluation runs, audit-chain verification, users |
| Plain status words: "You meet the listed conditions", "We need a little more information", "You don't meet one of the listed conditions" | |
| Scheme pages in 7 sections: what it is, what it gives, who it's for, your conditions, documents, how to apply, sources | |
| Optional certificate check: consent → upload/camera/PDF → confirm or correct what was read → a plain outcome (no scores) | |
| Saved schemes, latest results, progressive profile, delete-everything, activity record | |

Missing information is never guessed: an unanswered condition stays *unknown* (Strong Kleene `U`), and the person
is asked for it.

## Repository layout

```
bharatgov_app/
  backend/     FastAPI + MongoDB Atlas (Vector Search) — retrieval, eligibility, ranking, documents, audit
  frontend/    React 19 + TypeScript + Vite — SAHAJ citizen app and staff pages
  docs/        ARCHITECTURE, SETUP, DEPLOYMENT, SECURITY, API, TEST_REPORT, RESEARCH_MAPPING
  docker-compose.yml   Atlas Local + backend + nginx-served frontend (not verified here — see DEPLOYMENT)
```

## Quick start (development)

```powershell
cd backend; pip install -r requirements.txt -r requirements-dev.txt; python run_dev.py
```

```powershell
cd frontend; npm ci; npm run dev
```

Open http://localhost:5173. The development backend uses an **in-process mongomock adapter labelled "dev-adapter"**
(not Atlas); the UI shows a "Development adapters active" notice on the admin page. Demo accounts (`citizen`,
`reviewer`, `admin`) exist only in development — see [docs/SETUP.md](docs/SETUP.md).

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — components, data flow, the SAHAJ front end
- [docs/SETUP.md](docs/SETUP.md) — local setup, models, OCR, demo data
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Docker / Atlas deployment notes
- [docs/SECURITY.md](docs/SECURITY.md) — threat model, controls, privacy, what is *not* claimed
- [docs/API.md](docs/API.md) — HTTP endpoints and roles
- [docs/TEST_REPORT.md](docs/TEST_REPORT.md) — what was tested, how, and what was not
- [docs/RESEARCH_MAPPING.md](docs/RESEARCH_MAPPING.md) — paper sections, equations, Algorithms 1–4 and
  Proposition 1 mapped to code, with deviations

## Status of translations

English strings are reviewed. **Hindi, Punjabi and Telugu translations are machine-assisted and await review by native
speakers**; the language menu says so (`TRANSLATION_REVIEWED` in `frontend/src/lib/i18n.tsx`).
