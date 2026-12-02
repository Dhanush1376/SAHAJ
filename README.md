# BharatGov Intelligence · SAHAJ

**Multilingual, explainable discovery of government welfare schemes, with eligibility checks and certificate
consistency checks.**

This repository holds the IEEE research paper *BharatGov Intelligence* and **SAHAJ**, its working prototype: a
mobile-first web app where a person can describe their situation in English, Hindi or Punjabi, see which schemes
may suit them, find out exactly which conditions they meet, and check a certificate before applying.

> **Research prototype.** Every scheme in the app is *Synthetic demonstration data — not an official government
> scheme.* SAHAJ is not a government website and is not affiliated with any government body. **Nothing has been
> empirically evaluated**: no accuracy, recall, nDCG, OCR or usability figures are claimed anywhere.

## Why

Hundreds of central and state schemes exist, but people miss benefits because the information is scattered, the
rules are long and often not in their language, eligibility depends on many conditions, and applications are
rejected over certificate mismatches. General chatbots can also state eligibility confidently with no source.

## How it works

| Part | What it does |
|---|---|
| **Multilingual retrieval** | Finds the exact rule *clauses* that match a question in English, Hindi or Punjabi (shared multilingual encoder + MongoDB Atlas Vector Search). Answers quote only those clauses, and every sentence is checked against its source. |
| **Eligibility engine** | Turns each scheme's rules into precise conditions. Each condition is *met*, *not met* or *unknown*. Missing information is **never guessed**; the app asks one question at a time. **No AI model decides eligibility.** |
| **Personal ranking** | Orders schemes with a gradient-boosted ranker and shows a short "why this is shown" for each one. |
| **Certificate check** | Reads an uploaded certificate (text layer or OCR), lets the person confirm what was read, and checks it against the same rules. Unusual signals only send it to a human reviewer. **It never says "fraud".** |
| **Trust and privacy** | Accounts with roles (citizen, reviewer, admin) enforced on the server, a tamper-evident activity log, no Aadhaar storage, and delete-everything. |

> Document consistency signals are intended to assist review. They do not establish forgery or fraud. A human
> reviewer and the issuing authority retain the decision.

## Repository layout

```
BharatGov_Research_Paper/   IEEE paper: main.tex, algorithms/, figures/, references, PDF/DOCX builds
bharatgov_app/
  backend/                  FastAPI + MongoDB Atlas Vector Search (Python 3.13)
  frontend/                 SAHAJ: React 19 + TypeScript + Vite
  docs/                     Architecture, setup, deployment, security, API, test report, research mapping
  docker-compose.yml        Atlas Local + backend + nginx front end (not yet verified, see DEPLOYMENT)
.github/                    CI workflow, issue and pull-request templates
```

## Quick start

Needs Python 3.13 and Node 22.

```powershell
cd bharatgov_app/backend
pip install -r requirements.txt -r requirements-dev.txt
python run_dev.py
```

```powershell
cd bharatgov_app/frontend
npm ci
npm run dev
```

Open http://localhost:5173. Development uses a clearly labelled in-memory database adapter instead of Atlas and
creates demo accounts `citizen`, `reviewer` and `admin`. See
[bharatgov_app/docs/SETUP.md](bharatgov_app/docs/SETUP.md) for models, OCR and passwords.

## Tests

```powershell
cd bharatgov_app/backend; python -m pytest -q
```

```powershell
cd bharatgov_app/frontend; npx vitest run
```

Last local run: 101 backend tests and 20 front-end tests passed. CI skips the tests that need large model
downloads (`-m "not models and not ocr"`). These are software tests, not an evaluation. See
[TEST_REPORT.md](bharatgov_app/docs/TEST_REPORT.md).

## Documentation

- [Architecture](bharatgov_app/docs/ARCHITECTURE.md)
- [Setup](bharatgov_app/docs/SETUP.md)
- [Deployment](bharatgov_app/docs/DEPLOYMENT.md)
- [Security and privacy](bharatgov_app/docs/SECURITY.md)
- [HTTP API](bharatgov_app/docs/API.md)
- [Test report](bharatgov_app/docs/TEST_REPORT.md)
- [Paper-to-code mapping](bharatgov_app/docs/RESEARCH_MAPPING.md)

## Team

Department of Computer Science and Engineering, Lovely Professional University, Phagwara, Punjab, India.

| Member | Main area |
|---|---|
| Dhanush | System architecture, FastAPI backend and APIs, MongoDB Atlas and vector search, retrieval-and-answer pipeline, follow-up questions, SAHAJ front end, security and audit log, admin ingestion, integration, testing and documentation |
| Aditya Singh | Personalised ranking (XGBoost LambdaMART) and TreeSHAP explanations |
| Tarun Kumar | Multilingual processing: script detection, normalisation, embeddings, similarity search, translations |
| Akash Yadav | Certificate reading (OCR), consistency signals, risk routing and the reviewer interface |
| Sonu Kumar | Three-valued eligibility logic, Proposition 1 and the evaluation framework |

## Not claimed

No legal compliance (including India's DPDP Act, 2023) is claimed without a qualified legal review. Thresholds are
the paper's illustrative values and are uncalibrated. Hindi and Punjabi strings await review by native speakers.
