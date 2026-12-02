"""Development launcher: `python run_dev.py` (from backend/).

Uses cached Hugging Face models without network checks when they are already
downloaded (set HF_HUB_OFFLINE=0 to allow downloads on first run).
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", os.environ["HF_HUB_OFFLINE"])
os.chdir(Path(__file__).resolve().parent)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn  # noqa: E402

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=os.environ.get("BG_HOST", "127.0.0.1"), port=int(os.environ.get("BG_PORT", "8000")),
                reload=False, log_level="info")
