"""Offline only: frozen checks, V3 audit, paired rollout replay and derived reporting."""

import argparse
from pathlib import Path

import audit
import diagnose
import score
import transfer_report
from seal import DATA, verify


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--out", type=Path, default=DATA / "recomputed")
    opts = p.parse_args()
    out = opts.out.resolve()
    if (
        not out.is_relative_to(DATA)
        or out == DATA
        or out.relative_to(DATA).parts[0] in {"results", "live", "preparation", "training", "smoke"}
    ):
        p.error("choose a new report directory under reports-v3.5/")
    verify()
    audit.run(out)
    score.score(out, opts.device)
    diagnose.run(out)
    transfer_report.export(out)
    for file in (
        "episodes.csv",
        "groups.csv",
        "health.csv",
        "TABLES.md",
        "learning.svg",
        "ablation.csv",
        "failure-index.csv",
    ):
        ref = DATA / "results" / file
        fresh = out / file
        if ref.read_bytes() != fresh.read_bytes():
            raise ValueError("mismatch: " + file)
    print("Reproduced paired trials and outcomes in", out)


if __name__ == "__main__":
    main()
