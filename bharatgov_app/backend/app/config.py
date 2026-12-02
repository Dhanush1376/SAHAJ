"""Environment-based configuration.

Every threshold the paper leaves for calibration (gamma, epsilon, theta, eta, tau,
risk weights) is configurable here and documented in docs/RESEARCH_MAPPING.md.
Values are *uncalibrated defaults*; the paper (Sec. VIII) states they await data.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_prefix="BG_", extra="ignore")

    env: Literal["development", "production", "test"] = "development"
    app_name: str = "BharatGov Intelligence"

    # --- Database -----------------------------------------------------------
    # "atlas": real MongoDB Atlas + $vectorSearch. "dev": in-process mongomock +
    # exact cosine (clearly-labelled development adapter, NOT Atlas).
    db_mode: Literal["atlas", "dev"] = "dev"
    mongodb_uri: str = ""
    mongodb_db: str = "bharatgov"
    atlas_vector_index: str = "clause_vector_index"
    atlas_num_candidates_factor: int = 10  # numCandidates = factor * k (HNSW ef)
    dev_snapshot_path: Path = BACKEND_DIR / "data" / "runtime" / "dev_db_snapshot.json"

    # --- Security -----------------------------------------------------------
    jwt_secret: str = Field(default="dev-only-insecure-secret-change-me", min_length=16)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    rate_limit_per_minute: int = 120
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    seed_demo_users: bool = True

    # --- Encoder (shared g for clauses and queries, Eq. 2) ------------------
    # "sentence-transformers" uses encoder_model; "hashing-dev" is a labelled
    # character n-gram fallback for offline tests only.
    encoder_backend: Literal["sentence-transformers", "hashing-dev"] = "sentence-transformers"
    encoder_model: str = "intfloat/multilingual-e5-small"
    encoder_query_prefix: str = "query: "      # E5 convention; blank for LaBSE/MuRIL
    encoder_passage_prefix: str = "passage: "

    # --- Retrieval (Algorithm 1) ---------------------------------------------
    retrieval_k: int = 24
    retrieval_per_scheme_cap_m: int = 3
    retrieval_token_budget_B: int = 900
    retrieval_min_similarity: float = 0.0
    duplicate_similarity: float = 0.97  # clause-vs-clause cosine above which = duplicate

    # --- Eligibility (Algorithm 2) -------------------------------------------
    gamma: float = 0.85  # confidence threshold (Table III example value)

    # --- Generation & citation checking (Eq. 6) ------------------------------
    llm_provider: Literal["extractive", "anthropic", "openai-compatible"] = "extractive"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    openai_compatible_base_url: str = "http://localhost:11434/v1"
    openai_compatible_model: str = "llama3.1"
    openai_compatible_api_key: str = ""
    nli_backend: Literal["transformers", "lexical-proxy"] = "transformers"
    nli_model: str = "MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli"
    eta: float = 0.5  # NLI entailment threshold
    regenerate_failed_sentences: bool = True

    # --- Ranking (Algorithm 3) -----------------------------------------------
    recency_tau_days: float = 365.0
    explanation_size_h: int = 3
    ranking_model_dir: Path = BACKEND_DIR / "data" / "runtime" / "ranking_models"

    # --- Documents (Algorithm 4) ---------------------------------------------
    upload_dir: Path = BACKEND_DIR / "data" / "runtime" / "uploads"
    max_upload_mb: int = 10
    ocr_engine: Literal["paddleocr", "tesseract", "auto"] = "auto"
    text_layer_token_confidence: float = 0.99  # born-digital text: no OCR noise
    min_text_layer_chars: int = 40
    epsilon_default: float = 0.10  # relative-deviation tolerance (Eq. 17)
    nu: float = 1.0                # Eq. 17 denominator floor
    theta: float = 0.40            # review threshold (Eq. 19)
    risk_weights: dict[str, float] = {
        "stated_vs_certified_mismatch": 0.20,
        "rule_violation": 0.20,
        "out_of_validity_window": 0.15,
        "identifier_check_failed": 0.10,
        "visual_layout_irregularity": 0.10,
        "visual_compression_inconsistency": 0.05,
        "low_field_confidence": 0.10,
        "missing_mandatory_fields": 0.10,
    }
    critical_signals: list[str] = ["rule_violation", "out_of_validity_window"]
    document_retention_days: int = 90
    file_encryption_key: str = ""   # base64 32-byte key -> AES-256-GCM at rest for uploads
    malware_scan_cmd: str = ""      # e.g. "clamscan --no-summary {path}" (exit 0 = clean)
    consent_version: str = "2026-12-v1"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    total = sum(s.risk_weights.values())
    if abs(total - 1.0) > 1e-6 or any(w < 0 for w in s.risk_weights.values()):
        raise ValueError(f"risk_weights must be non-negative and sum to 1 (got {total})")
    if s.env == "production" and s.jwt_secret.startswith("dev-only"):
        raise ValueError("BG_JWT_SECRET must be set in production")
    if s.env == "production" and s.db_mode != "atlas":
        raise ValueError("Production requires BG_DB_MODE=atlas")
    return s
