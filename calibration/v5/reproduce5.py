"""Rebuild V5 scoring and visualizations from tapes, physical initializers and model weights."""

import argparse, gzip, zipfile
from pathlib import Path
import torch
import numpy as np
from shared5 import ROOT, CFG, OUT, V41, verify, read, validate, sha, write, csvout, rows, csvread
from design5 import check
from batch5 import review
from simulation5 import simulation
from select5 import selection, demonstrate
from search5 import search
from tables5 import load_stage, tabulate
from plots5 import render, learning, overview
from cold_analysis import cold, simulate
from evidence5 import analyze, report


def checks():
    legacy = read(OUT / "v41-snapshot.json")
    validate(legacy)
    print("legacy files intact", len(legacy))
    for stage in ("first", "final", "cold"):
        verify(stage)
    with zipfile.ZipFile(OUT / "SkulGym-V5-baseline.zip") as z:
        for name in ("sim_two.csv", "live_stop.csv"):
            assert z.read(name) == (OUT / "review" / name).read_bytes()
    decision = read(OUT / "training-decision.json")
    assert decision["hash"] == sha(OUT / "first/session.json")
    assert (
        read(OUT / "first/session.json")["finished"]
        <= decision["time"]
        < read(OUT / "final-lock.json")["locked"]
    )
    for p in read(V41 / "freeze.json")["hashes"]:
        assert sha(ROOT / p) == legacy[p]
    for name in ("first", "final", "cold"):
        assert read(OUT / name / "session.json")["freeze"] == sha(OUT / f"{name}-lock.json")


def same(a, b):
    if a.suffix == ".json":
        ok = read(a) == read(b)
    elif a.name.endswith("csv.gz"):
        with gzip.open(a) as first, gzip.open(b) as second:
            ok = first.read() == second.read()
    else:
        ok = sha(a) == sha(b)
    if not ok:
        raise ValueError("failed reproduction " + str(a))


def indices(folder):
    records = []
    for stage in ("first", "final", "cold"):
        for r in csvread(folder / f"{stage}-index.csv"):
            records.append(
                dict(
                    stage=stage,
                    trial=r["id"],
                    split=r["split"],
                    name=r["name"],
                    file=r["file"],
                    policy=r["policy"],
                    binding=r["binding"],
                    rep=r["rep"],
                    lead=r["lead"],
                    sha256=r["sha256"],
                    status=r["status"],
                )
            )
    csvout(folder / "raw-index.csv", records)


def run(device, assemble=False, full=False):
    if not __debug__:
        raise RuntimeError("run without -O")
    if device == "cpu":
        torch.set_num_threads(2)
    folder = OUT / ("results" if assemble else "recomputed")
    folder.mkdir(parents=True, exist_ok=True)
    checks()
    if not assemble:
        csvout(folder / "split.csv", check())
        review(folder, device, device == "cuda")
        selection(folder, device)
        demonstrate(folder, device)
        for name in ("first", "final"):
            simulation(name, folder, device, device == "cuda")
        simulate(folder, device)
    stages = {}
    primary = []
    for stage in ("first", "final"):
        data, tapes = load_stage(stage, folder, device)
        stages[stage] = tapes
        primary += data
    tabulate(folder, primary)
    stages["cold"] = cold(folder, primary)
    indices(folder)
    analyze(folder, stages)
    from sensitivity5 import analyze as sensitivity

    sensitivity(folder, stages)
    render(folder, stages)
    overview(folder)
    learning(folder)
    report(folder)
    if full:
        if device != "cuda":
            raise RuntimeError("full teacher generation requires CUDA")
        parent = OUT / "recomputed"
        i = 1
        while (parent / f"teacher-{i}").exists():
            i += 1
        dest = parent / f"teacher-{i}"
        search(dest, limit=1600)
        same(dest / "choices.json", OUT / "teacher/choices.json")
        same(dest / "failures.csv", OUT / "teacher/failures.csv")
        with np.load(dest / "examples.npz") as a, np.load(OUT / "teacher/examples.npz") as b:
            for k, v in a.items():
                np.testing.assert_array_equal(v, b[k])
    if not assemble:
        for p in sorted((OUT / "results").iterdir()):
            if p.suffix == ".png" or p.name.endswith(("-integrity.json", "-sim.jsonl.gz")):
                continue
            same(p, folder / p.name)
    print("verified", folder)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--assemble", action="store_true", help="Render the original reports only")
    p.add_argument("--search", action="store_true", help="Repeat the complete teacher generation")
    opts = p.parse_args()
    if opts.device == "cuda":
        with torch.cuda.stream(torch.cuda.Stream()):
            run(opts.device, opts.assemble, opts.search)
    else:
        run(opts.device, opts.assemble, opts.search)
