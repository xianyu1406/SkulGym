"""Command-line runner for the two sealed V5.1.1 cohorts."""

import argparse
from common511 import OUT
from sim511 import run

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=("timing", "exam"))
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    folder = OUT / ("results" if args.record else "recomputed")
    folder.mkdir(exist_ok=True)
    run(args.phase, folder, args.device, args.device == "cuda")
