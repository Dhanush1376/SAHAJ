"""FastAPI gateway (Fig. 1). Run: uvicorn app.main:app --reload (from backend/)."""
from __future__ import annotations

import json
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db.store import backend_label, ensure_indexes, load_dev_snapshot, save_dev_snapshot


class JsonFormatter(logging.Formatter):
    SAFE_EXTRA = ("rid", "method", "path", "status", "ms")

    def format(self, r: logging.LogRecord) -> str:
        d = {"ts": self.formatTime(r), "level": r.levelname, "logger": r.name, "msg": r.getMessage()}
        d.update({k: getattr(r, k) for k in self.SAFE_EXTRA if hasattr(r, k)})
        if r.exc_info:
            d["exc"] = self.formatException(r.exc_info).splitlines()[-1]
        return json.dumps(d, ensure_ascii=False)


def setup_logging() -> None:
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [h]
    root.setLevel(logging.INFO)
    for noisy in ("httpx", "urllib3", "transformers", "sentence_transformers", "ppocr", "paddlex"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


log = logging.getLogger("bharatgov")


def startup() -> dict:
    from app.services import document_service, repo

    s = get_settings()
    s.upload_dir.mkdir(parents=True, exist_ok=True)
    s.ranking_model_dir.mkdir(parents=True, exist_ok=True)
    loaded = load_dev_snapshot()
    ensure_indexes()
    info = {"db": backend_label(), "snapshot_loaded": loaded}
    if s.env != "production":
        info["seed"] = repo.seed_synthetic_corpus()
        info["demo_users"] = repo.seed_demo_users()
    info["reindexed"] = repo.reindex_if_encoder_changed()
    info["purged_documents"] = document_service.purge_expired()
    if s.db_mode == "atlas":
        from app.core.embeddings import get_encoder
        from app.db.vector import create_atlas_vector_index

        info["atlas_vector_index"] = create_atlas_vector_index(get_encoder().dim)
    log.info("startup %s", json.dumps(info, default=str))
    return info


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    app.state.startup = startup()
    yield
    save_dev_snapshot()


def create_app() -> FastAPI:
    from app.api import routes_docs_admin, routes_eval, routes_public
    from app.security.middleware import RateLimitMiddleware, RequestContextMiddleware

    s = get_settings()
    app = FastAPI(title="BharatGov Intelligence API", version="0.1.0", lifespan=lifespan,
                  description="Retrieval-grounded scheme discovery, three-valued eligibility, explainable ranking and "
                              "document consistency checking (research prototype; advisory only).",
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"])
    app.include_router(routes_public.router)
    app.include_router(routes_docs_admin.router)
    app.include_router(routes_eval.router)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError):
        # do not echo submitted values back (may contain personal data)
        return JSONResponse({"detail": [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]}, status_code=422)

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.exception("unhandled error")
        return JSONResponse({"detail": "Internal error"}, status_code=500)

    @app.get("/api/health")
    def health():
        from app.core.embeddings import get_encoder
        from app.core.generation import get_provider

        return {"status": "ok", "database": backend_label(), "encoder": get_encoder().name,
                "generator": get_provider().name, "env": s.env,
                "notice": "Research prototype. No empirical evaluation has been completed. Outputs are advisory."}

    return app


app = create_app()
