"""V2 historical entry point. The original estimator runs from verified frozen code."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT / "reports-v2/recomputed")
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    options = p.parse_args()
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/v2.py"),
            "--mode",
            "reproduce",
            "--out",
            str(options.out),
            "--device",
            options.device,
        ],
        check=True,
    )
