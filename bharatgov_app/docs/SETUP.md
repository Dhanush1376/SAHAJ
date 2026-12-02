# Local setup

Tested on Windows 11 with Python 3.13 and Node 22. Linux/macOS should work the same way but were not tried.

## 1. Backend

```powershell
cd bharatgov_app/backend
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
copy .env.example .env      # then edit; never commit .env
python run_dev.py           # http://127.0.0.1:8000  (BG_HOST / BG_PORT to change)
```

- **Models.** The first run downloads `intfloat/multilingual-e5-small` (encoder) and
  `MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli` (citation NLI) from Hugging Face. `run_dev.py` sets
  `HF_HUB_OFFLINE=1` by default; set `HF_HUB_OFFLINE=0` for the first run so the models can download.
- **Database.** `BG_DB_MODE=dev` (default) uses an in-process **mongomock adapter** with exact cosine search,
  persisted to `data/runtime/dev_db_snapshot.json`. It is labelled "dev-adapter: mongomock (not Atlas)" in
  `/api/admin/health` and on the admin page. For real Atlas Vector Search set `BG_DB_MODE=atlas` and
  `BG_MONGODB_URI`; the vector index (`clause_vector_index`) is created on start-up.
- **Seed data.** On first start the backend loads 8 *synthetic* demonstration schemes, their clauses and approved
  rules (`app/seed/synthetic_schemes.py`). Each is marked "Synthetic demonstration data — not an official
  government scheme."
- **OCR (optional).** PDFs with a text layer need no OCR. For photos/scans install one engine:
  `pip install -r requirements-ocr.txt` (PaddleOCR), or Tesseract + `pytesseract`. `BG_OCR_ENGINE=auto` picks
  whichever is available; if none is, image uploads end in a clear "couldn't read" outcome.
- **Generation.** `BG_LLM_PROVIDER=extractive` (default) answers with verbatim clause sentences and needs no API
  key. `anthropic` or `openai-compatible` can phrase answers from the same evidence; they never decide eligibility,
  and every factual sentence is still citation-checked.

### Demo accounts (development only)

When `BG_ENV=development` and `BG_SEED_DEMO_USERS=true`, three accounts are created: `citizen`, `reviewer`,
`admin`. Their password is `BG_DEMO_PASSWORD`, or `demo-pass-2026` if unset. Production refuses to seed them.

## 2. Front end

```powershell
cd bharatgov_app/frontend
npm ci
npm run dev        # http://localhost:5173, proxies /api to http://127.0.0.1:8000
```

Other scripts: `npm test` (Vitest), `npm run build` (type-check + production bundle in `dist/`).

## 3. Synthetic certificates for trying the document flow

```powershell
cd bharatgov_app/backend
python -m scripts.make_synthetic_docs --out ..\..\synthetic_docs --n 1 --seed 3
```

This writes clearly synthetic income certificates in several variants: correct, rule_violation, expired,
bad_identifier, missing_field and tampered_font (PDF), plus poor_scan and tampered_image (JPG). They name a
"Demo Tehsil Office (synthetic)" and carry no real person's data. **Do not upload real certificates** unless the
person has given explicit written consent.

## 4. Running the tests

```powershell
cd bharatgov_app/backend; $env:HF_HUB_OFFLINE="1"; python -m pytest -q
```

```powershell
cd bharatgov_app/frontend; npx vitest run
```

See [TEST_REPORT.md](TEST_REPORT.md) for what these cover.
