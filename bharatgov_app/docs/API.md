# HTTP API

Base path `/api`. JSON unless noted. Authenticated calls send `Authorization: Bearer <access token>`.
Interactive OpenAPI docs are served at `/api/docs` (schema at `/api/openapi.json`).

**Access** column: *public*; *optional* (works signed out, and links results to the account when signed in);
*user* (any signed-in role); *citizen* (citizen or admin); *reviewer* (reviewer or admin); *admin*.

## Auth

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/auth` | public | Auth flow description, token URL, access-token lifetime, roles |
| POST | `/auth/register` | public | Create a citizen account → token pair |
| POST | `/auth/login` | public | Username + password (form) → token pair |
| POST | `/auth/refresh` | public | Rotate refresh token → new pair |
| POST | `/auth/logout` | user | Revoke refresh token |
| GET | `/auth/me` | user | Current user and role |

## Schemes and retrieval (Lane A)

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/schemes?lang=&page=&page_size=&q=` | public | Scheme cards (synthetic flag, benefit, states) |
| GET | `/schemes/{id}` | public | Scheme detail, sources and verification date |
| GET | `/schemes/{id}/clauses` | public | Clause text (with language) used as evidence |
| GET | `/schemes/{id}/rules` | public | Approved rules only |
| GET | `/schemes/{id}/documents` | public | Required/optional documents |
| GET | `/attributes?lang=` | public | Profile attribute definitions: type, options, labels, questions, sensitivity |
| POST | `/search` | optional | Full advisory flow: understand → retrieve (Alg. 1) → evaluate (Alg. 2) → rank (Alg. 3) → cited answer |
| POST | `/retrieval` | public | Retrieval only: top-k clauses and selected evidence |
| POST | `/understand` | public | Facts extracted from a query |

## Eligibility (Lane B)

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/eligibility/evaluate` | optional | `{scheme_id, profile, lang}` → status T/F/U, group outcomes, trace, missing attributes |
| POST | `/eligibility/session` | optional | Start a follow-up session |
| GET | `/eligibility/session/{id}` | optional | Session state (owner only when it is linked to an account) |
| POST | `/eligibility/follow-up` | optional | `{session_id, answers, lang, scheme_ids}`; `null` removes an answer; re-evaluates and reports changed outcomes |
| POST | `/ranking` | optional | Rank candidate schemes with TreeSHAP explanations |
| GET | `/ranking/explanations` | public | Feature-group names used in explanations |

## Citizen account

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET / PUT / DELETE | `/profile` | user | Read, update (single attributes allowed; `null` removes) or delete all personal data |
| GET | `/saved-schemes` | user | Saved scheme cards |
| POST / DELETE | `/saved-schemes/{id}` | user | Save or unsave |
| GET | `/sessions` | user | Own sessions |
| GET | `/my/audit` | user | Own activity records |
| GET | `/my/evaluations` | user | Latest eligibility results |

## Documents (Lane C)

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/documents/consent` | public | Consent text, version, retention, accepted types, size limit |
| POST | `/documents/upload` | citizen | Multipart: `file, scheme_id, consent=true, consent_version, language` |
| GET | `/documents` | user | Own documents |
| GET | `/documents/{id}` | user | Document, assessment (staff view) or plain review outcome (citizen view) |
| GET | `/documents/{id}/file` | user | File bytes (owner or staff) |
| GET | `/documents/{id}/fields` | user | Extracted fields with confidence and pattern check |
| POST | `/documents/{id}/confirm` | citizen | Confirm or correct fields → assessment, routing, profile change, eligibility |
| POST | `/documents/{id}/validate` | citizen | Re-run validation |
| GET | `/documents/{id}/review` | user | Review status |
| DELETE | `/documents/{id}` | user | Delete file and fields (an audit record stays) |

## Review and administration

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/review/queue` | reviewer | Queue by priority ρ |
| GET | `/review/{id}` | reviewer | Item with signals and evidence |
| POST | `/review/{id}/action` | reviewer | `consistent`, `request_resubmission`, `refer_to_issuing_authority` or `unable_to_assess` (there is no "fraudulent" outcome) |
| POST | `/documents/{id}/review` | reviewer | Same, addressed by document |
| GET | `/admin/sources`, `/admin/ingestion` | admin | Ingested sources |
| POST | `/admin/ingestion` | admin | Ingest an official HTTPS source or a file → clauses and *proposed* rules |
| GET | `/admin/schemes`, `/admin/clauses`, `/admin/rules` | admin | Inspect |
| POST | `/admin/schemes/{id}/verify` | admin | Mark a scheme's sources verified |
| POST | `/admin/rules/review` | admin | Approve or reject a proposed rule (versioned) |
| GET / POST | `/admin/ranking/scenarios` | admin | Ranking scenarios (synthetic profiles) |
| POST | `/admin/ranking/labels` | admin | Expert grade 0–3 for a scenario/scheme pair |
| POST | `/admin/ranking/train` | admin | Train LambdaMART; models trained on synthetic labels are flagged |
| GET | `/admin/ranking/models` | admin | Trained models and metadata |
| GET | `/admin/audit` | admin | Audit records with filters |
| GET | `/admin/review-queue`, POST `/admin/review/{id}/assign` | admin | Queue oversight |
| GET / POST | `/admin/users` | admin | Users |
| GET | `/admin/health` | admin | Components in use, dev-adapter notices, audit-chain verification, counts |
| POST | `/admin/evaluation/run` | admin | Run an evaluation suite on a labelled dataset |
| GET | `/admin/evaluation/runs`, `/admin/evaluation/datasets` | admin | Past runs and available datasets |
| GET | `/health` | public | Liveness |

Errors use FastAPI's `{"detail": …}` form. Rate-limited responses return 429 with `Retry-After`.
