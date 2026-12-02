"""Test configuration. Unit/integration tests run with the clearly-labelled development
encoder (hashing-dev) and lexical-proxy NLI so they are fast and offline. Tests that
need the real multilingual models are marked `models` (run: pytest -m models)."""
import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="bg_test_"))
os.environ.update({
    "BG_ENV": "test", "BG_DB_MODE": "dev", "BG_ENCODER_BACKEND": os.environ.get("BG_TEST_ENCODER", "hashing-dev"),
    "BG_NLI_BACKEND": os.environ.get("BG_TEST_NLI", "lexical-proxy"), "BG_DEV_SNAPSHOT_PATH": str(_TMP / "snap.json"),
    "BG_UPLOAD_DIR": str(_TMP / "uploads"), "BG_RANKING_MODEL_DIR": str(_TMP / "models"),
    "BG_RATE_LIMIT_PER_MINUTE": "100000", "BG_DEMO_PASSWORD": "demo-pass-2026", "BG_OCR_ENGINE": "paddleocr",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def pytest_configure(config):
    config.addinivalue_line("markers", "models: requires the real multilingual encoder / NLI models")
    config.addinivalue_line("markers", "ocr: requires PaddleOCR models")


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def _login(client, username, password="demo-pass-2026"):
    r = client.post("/api/auth/login", data={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="session")
def tokens(client):
    return {u: _login(client, u) for u in ("citizen", "reviewer", "reviewer2", "admin")}


@pytest.fixture(scope="session")
def auth(tokens):
    return {u: {"Authorization": f"Bearer {t['access_token']}"} for u, t in tokens.items()}


@pytest.fixture(scope="session")
def second_citizen(client):
    r = client.post("/api/auth/register", json={"username": "citizen_b", "password": "another-pass-1"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def d4_dir():
    from app.evaluation.synth_docs import generate

    d = _TMP / "d4"
    certs = generate(d, 1, 21)
    return d, {c.variant: c for c in certs}
