# Security, privacy and responsible use

This is a research prototype. It has **not** had an independent security audit, and **no legal compliance (including
with India's Digital Personal Data Protection Act, 2023) is claimed** without a qualified legal review.

## Principles enforced in code

| Principle | How |
|---|---|
| An LLM never decides eligibility | `core/eligibility.py` is deterministic. Generators only phrase evidence; the default `extractive` provider uses no LLM |
| Missing information is never imputed | Absent or low-confidence (< γ) attributes evaluate to `U`; the UI asks for them |
| Unapproved source text is not authoritative | Extracted rules start as `proposed` (sources as `pending_verification`); only approved rules are evaluated, and a scheme with none says so (`no_approved_rules`) |
| No automatic fraud verdicts | Document signals only set review priority; nothing is rejected on risk. Outcomes never use "fraudulent". The citizen view shows plain sentences; staff see the verbatim disclaimer below |
| Real services are never silently swapped for fakes | Dev adapters (mongomock, `hashing-dev` encoder, `lexical-proxy` NLI) are labelled in `/api/admin/health` and in the UI |
| Synthetic data is labelled | Every seeded scheme reads "Synthetic demonstration data — not an official government scheme." |

> Document consistency signals are intended to assist review. They do not establish forgery or fraud. A human
> reviewer and the issuing authority retain the decision.

## Authentication and access control

- Passwords hashed with bcrypt. JWT access tokens (15 min, HS256, `jti`) and rotating refresh tokens (7 days),
  stored as hashes and revocable on logout.
- Roles `citizen`, `reviewer` and `admin` are checked **on the backend** (`require_roles`). The front end hides staff
  links, but it does not enforce access.
- Reviewers can open only review items assigned to them (least-loaded assignment; admins can reassign).
- Citizens can read only their own documents, profile, evaluations and audit records (tested in
  `test_citizen_data_isolation`).
- Production refuses to start with the default secret or without Atlas, and never seeds demo users.

## Transport and HTTP hardening

- Security headers on every API response: `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Cache-Control: no-store`. nginx adds a strict Content-Security-Policy.
- Per-client rate limiting (`BG_RATE_LIMIT_PER_MINUTE`, default 120) and CORS restricted to configured origins.
- Request logs record method, path (no query string), status and duration only.

## Documents

- Upload requires sign-in and explicit consent (versioned; recorded in the audit log).
- Accepted types are checked against the file's magic bytes (PDF, JPEG, PNG), with a 10 MB limit.
- Optional AES-256-GCM encryption at rest (`BG_FILE_ENCRYPTION_KEY`) and an optional malware scan hook
  (`BG_MALWARE_SCAN_CMD`); files that fail the scan are blocked.
- Retention is 90 days by default. Citizens can delete any certificate at any time; deletion removes the file and
  extracted fields and keeps only an audit record that a deletion happened.
- **Aadhaar numbers are not requested or stored.** The consent screen says so. Do not add Aadhaar handling without a
  real process that requires it and an appropriate legal review.
- Use real certificates only with the person's explicit written consent. Never commit real citizen documents.

## Audit log

`core/audit.py` writes append-only records, each SHA-256-chained to the previous one. `verify_chain()` (shown on
the admin page) detects edits or deletions. Records are data-minimised (`_minimise`): values that could identify a
person are dropped or reduced to field names. `test_no_sensitive_data_in_audit` checks this.

## Front-end privacy

- Answers given without signing in stay in `sessionStorage` (this tab only). Saving them to a profile is an explicit
  action.
- Nothing personal is put into URLs. A typed Discover question can contain age, income or other details, so it is
  passed in router state, not as `?q=`; an old link that still carries `?q=` is moved into state and the address is
  cleaned on load.
- Profile → "Delete all my information" calls `DELETE /api/profile` after a confirmation sheet. Focus starts on
  Cancel, so the destructive action is never one keypress away.

## Secrets

All secrets come from environment variables (`BG_*`). `.env` is git-ignored; `.env.example` holds no real values.
Never commit secrets.

## Reporting

This is a research prototype with no production deployment. Report issues privately to the paper's corresponding
author.
