# Contributing

1. Create a branch from `master`.
2. Backend: `cd bharatgov_app/backend && python -m pytest -q`. Front end: `cd bharatgov_app/frontend && npx tsc --noEmit -p . && npx vitest run`.
3. Open a pull request and fill in the template.

## Rules for this project

- **Never commit secrets** (`.env`, keys, tokens) or **real citizen documents**. Use the synthetic samples.
- Do not store Aadhaar numbers.
- Eligibility is decided only by the deterministic rule engine. An LLM may phrase evidence, never decide.
- Never impute missing values; an unknown condition stays *unknown*.
- Never label a certificate as fraudulent. Signals only route it to a human reviewer.
- Do not report accuracy, recall, nDCG, OCR or usability numbers unless a real evaluation produced them.
- Development adapters must stay clearly labelled, and production must refuse them.
- New user-facing text needs English, Hindi and Punjabi strings in `frontend/src/lib/i18n.tsx`.
- Keep vector search on MongoDB Atlas Vector Search unless a documented, approved reason says otherwise.
