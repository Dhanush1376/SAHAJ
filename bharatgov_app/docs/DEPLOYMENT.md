# Deployment

> **Not verified.** Docker was not installed on the machine this prototype was built on, so `docker compose`
> has **not** been run end-to-end. The files below are provided as a starting point and must be tested before use.
> This is a research prototype; it has not had a security audit or legal review.

## Docker Compose (local full stack)

`docker-compose.yml` runs three services:

| Service | Image / build | Purpose |
|---|---|---|
| `atlas` | `mongodb/mongodb-atlas-local:8.0` | MongoDB with `$vectorSearch`, so the real Atlas code path is used |
| `backend` | `backend/Dockerfile` | FastAPI on port 8000 (internal only) with `BG_DB_MODE=atlas` |
| `frontend` | `frontend/Dockerfile` | Vite build served by nginx on **8080**; proxies `/api/` to the backend |

```powershell
copy backend\.env.example .env      # set MONGO_ROOT_PASSWORD, BG_JWT_SECRET, BG_FILE_ENCRYPTION_KEY …
docker compose up --build
```

Then open http://localhost:8080.

## MongoDB Atlas (cloud)

1. Create a cluster and a database user with least privilege on the `bharatgov` database.
2. Remove the `atlas` service from the compose file and set `BG_MONGODB_URI=mongodb+srv://…` in `.env`.
3. Start the backend once; it creates the vector index `clause_vector_index` (cosine, dimension of the encoder,
   filter fields for scheme metadata). Wait until Atlas reports the index as *READY*.
4. Restrict network access to the backend's egress addresses.

Vector search must stay on Atlas Vector Search; switching to another vector database needs a documented reason
and approval.

## Production settings checklist

| Setting | Why |
|---|---|
| `BG_ENV=production` | Refuses to start with the default JWT secret or without `BG_DB_MODE=atlas`; disables demo users |
| `BG_JWT_SECRET` | Long random value from a secret manager |
| `BG_FILE_ENCRYPTION_KEY` | Base64 of 32 random bytes → uploads are encrypted at rest with AES-256-GCM |
| `BG_MALWARE_SCAN_CMD` | e.g. `clamscan --no-summary {path}`; uploads that fail the scan are rejected |
| `BG_CORS_ORIGINS` | Only the real front-end origin |
| `BG_DOCUMENT_RETENTION_DAYS` | Retention promised in the consent text (default 90) |
| TLS | Terminate HTTPS in front of nginx; add `Strict-Transport-Security` there |

The nginx config sets `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a
Content-Security-Policy that allows only same-origin scripts, plus `data:`/`blob:` images (used for the favicon and
document previews).

## Before any real use

- Replace the synthetic schemes with official sources through the admin ingestion flow; extracted rules stay
  **unapproved and non-authoritative** until a reviewer approves each one.
- Have Hindi, Punjabi and Telugu strings reviewed by native speakers.
- Obtain a qualified legal review (including the DPDP Act, 2023). **No compliance is claimed.**
- Calibrate γ, η, θ and ε on real data (see [RESEARCH_MAPPING.md](RESEARCH_MAPPING.md)).
