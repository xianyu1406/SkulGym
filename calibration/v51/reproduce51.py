"""Single-command reconstruction. Never launches or controls a client."""

from pathlib import Path
import argparse, json, gzip
import numpy as np
import torch
from common51 import ROOT, OUT, CFG, read, write, csvout, csvread, sha, rows, verify
from design51 import verify_partition
from stress51 import predecessors, point, assign
from checks51 import check_sources, preparation, model_checks, teacher_check
from evaluation51 import run as simulate, review
from interventions51 import run as paired
from audit51 import audit, export_decisions
from alignment51 import compare, legacy
from diagnose51 import consistency, opening_transfer, teaching_diagnostics
from tables51 import controls, compile_tables, trainer_report
from visual51 import render, overview, learning


def extended_split(out):
    used, points = predecessors()
    result = []
    for stage in ("pressure", "handover"):
        cases = read(OUT / (stage + "-programs.json"))
        if stage == "pressure":
            assert assign(cases) == read(OUT / "pressure-order.json")
        for c in cases:
            from common51 import keyhash

            assert c["hash"] == keyhash(c["keys"]) and c["hash"] not in used
            p = point(c["state"])
            assert not (abs(points - p) < 1).all(1).any()
            result.append(
                dict(stage=stage, name=c["name"], hash=c["hash"], seed=c["seed"], **c["state"])
            )
            points = np.vstack([points, p])
            used.add(c["hash"])
    csvout(out / "extended-split.csv", result)


def same(a, b):
    if a.suffix == ".json":
        ok = read(a) == read(b)
    elif a.name.endswith(("csv.gz", "jsonl.gz")):
        with gzip.open(a) as aa, gzip.open(b) as bb:
            ok = aa.read() == bb.read()
    else:
        ok = sha(a) == sha(b)
    if not ok:
        raise ValueError("Reproduction mismatch " + str(a))


def render_results(out, device, stages=("live", "pressure", "handover")):
    packages = {}
    rawindex = []
    for stage in stages:
        trials, raw = audit(out, device, stage)
        sim = rows(out / ("sim.jsonl.gz" if stage == "live" else f"{stage}-sim.jsonl.gz"))
        packages[stage] = (trials, raw, sim)
        rawindex.extend(
            dict(
                stage=stage,
                id=t["id"],
                cohort=t["cohort"],
                policy=t.get("arm", t["policy"]),
                name=t["name"],
                rep=t["rep"],
                seed=t["seed"],
                hash=t["hash"],
                file=t["file"],
                sha256=t["sha256"],
                status=t["summary"]["status"],
            )
            for t in trials
        )
    csvout(out / "raw-index.csv", rawindex)
    data, stats = compile_tables(packages, out)
    controls(out, data)
    export_decisions(out, packages)
    compare(out, packages, device)
    consistency(out, packages)
    opening_transfer(out)
    render(out, packages)
    overview(out)
    learning(out)
    return data, stats


def run(device, assemble=False, full=False):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    if device == "cpu":
        torch.set_num_threads(2)
    out = OUT / ("results" if assemble else "recomputed")
    out.mkdir(exist_ok=True)
    check_sources()
    csvout(out / "split.csv", verify_partition())
    extended_split(out)
    legacy(out)
    preparation(out)
    trainer_report(out)
    model_checks(out, device)
    teacher_check(out, device)
    teaching_diagnostics(out)
    if not assemble:
        review(out, device)
        for stage in (False, True, "handover"):
            simulate(out, device, device == "cuda", stage)
        paired(out, device)
    if full:
        if device != "cuda":
            raise RuntimeError("--search needs CUDA")
        from teacher51 import generate

        dest = OUT / "recomputed" / "teacher"
        i = 1
        while dest.exists():
            dest = OUT / "recomputed" / f"teacher-{i}"
            i += 1
        generate(dest, device)
        same(dest / "branches.csv", OUT / "teacher/branches.csv")
        for f in ("states.npz", "examples.npz"):
            with np.load(OUT / "teacher" / f) as ref, np.load(dest / f) as fresh:
                for key, value in ref.items():
                    np.testing.assert_array_equal(value, fresh[key])
        print("full GPU teacher reconstruction passed")
    render_results(out, device)
    from report51 import report

    report(out)
    if not assemble:
        for file in sorted((OUT / "results").iterdir()):
            if (
                file.suffix == ".png"
                or file.name.endswith("-integrity.json")
                or file.name == "throughput.json"
            ):
                continue
            same(file, out / file.name)
        print("Exact comparison passed, including all three uncompressed simulation streams.")
    print("verified", out, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--search", action="store_true")
    p.add_argument(
        "--assemble",
        action="store_true",
        help="assemble original derived tables without changing tapes",
    )
    opts = p.parse_args()
    if opts.device == "cuda":
        with torch.cuda.stream(torch.cuda.Stream()):
            run(opts.device, opts.assemble, opts.search)
    else:
        run(opts.device, opts.assemble, opts.search)
