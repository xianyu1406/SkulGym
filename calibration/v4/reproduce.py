"""Recompute V4 from raw tapes and locked inputs in a separate directory."""

import argparse

import regression
from analyze import calib
from audit import controls, integrity, live
from design import OUT, ROOT
from inventory import inventory
from seal4 import read, sha, verify
from simulation import run
from tables import table


def compare(a, b):
    same = read(a) == read(b) if a.suffix == ".json" else a.read_bytes() == b.read_bytes()
    if not same:
        raise ValueError(f"Reproduction mismatch in {a.name}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument(
        "--archived",
        action="store_true",
        help="Build presentation files from the archived simulation",
    )
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    spec = verify()
    for name, digest in read(OUT / "engine-lock.json")["hashes"].items():
        if sha(ROOT / name) != digest:
            raise ValueError(name)
    if sha(ROOT / "calibration/v4live/bin/SkulGym.dll") != spec["plugin"]:
        raise ValueError("bridge digest")
    original = OUT / "results"
    out = original if args.archived else OUT / "recomputed"
    out.mkdir(parents=True, exist_ok=True)
    integrity(out)
    inventory(out)
    if not args.archived:
        from stride_check import run as check_stride

        check_stride(args.device, out)
        regression.run(out)
        compare(out / "legacy.json", OUT / "legacy.json")
        for label in ("probe", "check", "controls", "confirm", "edges"):
            calib(label, out, args.device)
            compare(out / (label + "-audit.json"), OUT / (label + "-audit.json"))
        run(out, args.device)
    trials, raw = live(out, args.device)
    controls(out)
    table(out, trials)
    proof = read(out / "integrity.json")
    if proof["policy"]["disagreements"] or proof["policy"]["max_abs_error"] > 0.0001:
        raise ValueError(proof["policy"])
    print(
        len(raw), "live recordings verified", proof["policy"], "timing flags", len(proof["flags"])
    )
    if (ROOT / "calibration/v4/diagnose.py").exists():
        from diagnose import diagnose

        diagnose(out, trials, raw)
    if (ROOT / "calibration/v4/visual.py").exists():
        from visual import generate

        generate(out, trials, raw)
    if not args.archived:
        for name in (
            "summary.json",
            "simulation.json",
            "counterfactuals.json",
            "branch-summary.json",
            "episodes.csv",
            "conditions.csv",
            "sim-vs-live.csv",
            "paired.csv",
            "index.csv",
            "raw-index.csv",
            "controls.json",
            "sessions.json",
            "failures.json",
            "RESULTS.md",
            "discrepancies.csv",
            "paths.csv",
            "training.csv",
            "curve.svg",
            "overview.svg",
            "replay.html",
            "dash.csv",
            "diagnostics.json",
            "metrics.csv",
            "checkpoints.csv",
        ):
            compare(out / name, original / name)
    print("OK", out)


if __name__ == "__main__":
    main()
