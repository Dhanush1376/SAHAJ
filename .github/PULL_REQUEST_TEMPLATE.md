## What does this change?

## How was it tested?

- [ ] `python -m pytest -q` (backend)
- [ ] `npx vitest run` and `npm run build` (front end)
- [ ] Tried in the browser (say which pages)

## Checklist

- [ ] No secrets, `.env` files or real citizen documents are included
- [ ] No accuracy / recall / nDCG / OCR / usability numbers are claimed without a real evaluation
- [ ] Eligibility is still decided by the rule engine, never by an LLM
- [ ] Missing information is still never guessed
- [ ] New user-facing text added in English, Hindi and Punjabi (translations flagged as unreviewed)
