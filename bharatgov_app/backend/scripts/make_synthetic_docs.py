"""Generate the synthetic D4 certificate set (PDF text-layer and scanned-image variants).

    python -m scripts.make_synthetic_docs --out data/synthetic_docs --n 2 --seed 11

Every file carries a visible "SYNTHETIC — NOT A REAL CERTIFICATE" watermark. Never mix
these with real documents; real documents require explicit written consent.
"""
import argparse
from pathlib import Path

from app.evaluation.synth_docs import generate


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("data/synthetic_docs"))
    ap.add_argument("--n", type=int, default=1, help="certificates per variant")
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    certs = generate(a.out, a.n, a.seed)
    for c in certs:
        print(f"{c.variant:16s} {c.file}")
    print(f"{len(certs)} files + manifest.json written to {a.out.resolve()}")


if __name__ == "__main__":
    main()
