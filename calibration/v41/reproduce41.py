"""Recompute all scores, paired simulations, teacher continuations and displays offline."""

import argparse
import gzip
import json
import zipfile
import torch
import numpy as np
from common41 import CFG, OUT, OLD, ROOT, check_session, csvout, read, rows, sha, keyhash
from seal41 import verify
from grading import recount
from audit41 import audit, inputs, verify_one
from sim41 import simulation, models
from physics41 import compare
from diagnostics41 import all_checks, csvread
from postmortem import interventions
from partition import check
from pick41 import choose
from tables41 import tables
from visual41 import generate
from batch41 import loadnet, Runner, prepare, paired, validate
from teacher import earlier, teach


def verify_sources():
    manifest = verify()
    old = read(OUT / "v4-snapshot.json")
    delta = [k for k, v in old.items() if not (ROOT / k).is_file() or sha(ROOT / k) != v]
    if delta:
        raise ValueError(delta)
    print("V4 snapshot", len(old), "files intact")
    with zipfile.ZipFile(OUT / "review/SkulGym-V4-review.zip") as archive:
        for key, name in (
            ("V4-base-diagnostic.csv", "base.csv"),
            ("V4-patch-diagnostic.csv", "patch.csv"),
            ("live-recount.csv", "recount/live-recount.csv"),
            ("split-overlap.csv", "recount/split-overlap.csv"),
        ):
            assert archive.read(key) == (OUT / "review" / name).read_bytes()
    assert manifest["actor"] == sha(OUT / "model/actor.npz")
    return manifest


def checkpoint_index(folder):
    records = []
    for group in ("train", "smoke"):
        for run in sorted((OUT / group).glob("*")):
            if not run.is_dir():
                continue
            head = read(run / "summary.json")
            log = [json.loads(line) for line in (run / "train.jsonl").read_text().splitlines()]
            files = sorted((run / "checkpoints").glob("*.pt"))
            assert len(log) == read(run / "settings.json")["updates"]
            assert [x["update"] for x in log if "validation" in x] == [
                int(f.stem.split("-")[1]) for f in files
            ]
            for file in files:
                upd = int(file.stem.split("-")[1])
                best = upd == head["update"]
                if best:
                    data = torch.load(file, map_location="cpu", weights_only=True)["net"]
                    net = torch.load(run / "agent.pt", map_location="cpu", weights_only=True)["net"]
                    assert all(torch.equal(v, net[k]) for k, v in data.items())
                    with np.load(run / "actor.npz") as z:
                        for j, i in enumerate((0, 2, 4)):
                            for v, k in (("w", "weight"), ("b", "bias")):
                                assert np.array_equal(z[f"{v}{j}"], data[f"actor.{i}.{k}"].numpy())
                records.append(
                    dict(
                        run=run.name,
                        group=group,
                        update=upd,
                        path=file.relative_to(OUT).as_posix(),
                        sha256=sha(file),
                        best=best,
                        selected=run.name == read(OUT / "freeze.json")["selected"] and best,
                    )
                )
    assert sum(x["selected"] for x in records) == 1
    csvout(folder / "checkpoints.csv", records)
    print("checkpoint verification", len(records))


def validation(folder, device):
    result = choose(folder)
    assert result == read(OUT / "selection.json")
    val = Runner(paired(prepare(read(CFG / "validation.json") * 3, device, seed=4764)), device)
    for r in result["all"]:
        f = OUT / "train" / r["run"]
        s = validate(val, loadnet(f / "agent.pt", device), read(f / "settings.json")["extra"])
        assert all(s[k] == r[k] for k in s), (r["run"], s)
    print("all selected validation outcomes match")


def legacy(folder):
    label = "legacy-live"
    session = check_session(label)
    spec = verify()
    assert session["plan_sha"] == sha(OUT / "legacy-order.json")
    assert session["actor"] == spec["actor"] == session["actor_after"]
    assert session["freeze"] == sha(OUT / "freeze.json")
    assert read(OUT / "legacy-order.json")["runner"] == sha(
        ROOT / "calibration/v41/legacy_live41.py"
    )
    weights = models()
    base = read(OLD / "order.json")
    ref = csvread(folder / "v4-corrected.csv")
    res = []
    for q, t in zip(read(OUT / "legacy-order.json")["order"], session["trials"], strict=True):
        assert all(t[k] == v for k, v in q.items())
        idx = q["baseline"]
        case = base[idx]["start"]
        verify_one(t, case | dict(hash=keyhash(case["keys"])), weights, spec["extra"], label)
        a = t["summary"]
        res.append(
            {k: t[k] for k in ("id", "name", "group", "baseline", "rep", "file", "sha256")}
            | dict(status=a["status"])
            | {
                k: a[k]
                for k in (
                    "clean",
                    "b1",
                    "loss",
                    "frames",
                    "miss",
                    "casts",
                    "full",
                    "dash_requests",
                    "attack_requests",
                )
            }
            | {
                "old_" + k: ref[idx][k]
                for k in (
                    "clean",
                    "b1",
                    "loss",
                    "frames",
                    "miss",
                    "casts",
                    "full",
                    "dash_requests",
                    "attack_requests",
                )
            }
        )
    csvout(folder / "legacy-pairs.csv", res)
    print(
        "independent regression",
        len(res),
        sum(t["clean"] for t in res),
        sum(t["b1"] for t in res if t["group"] == "ready"),
    )


def reporting(folder, device):
    from ablation41 import analyze_ablation

    analyze_ablation(folder, device)
    trials, raw = audit(folder, device)
    sim = sorted(rows(folder / "simulation.jsonl.gz"), key=lambda t: t["id"])
    inputs(folder, trials, raw, sim, device)
    tables(folder, trials, raw)
    generate(folder, trials, raw, sim)


def same(p, q):
    assert p.exists() and q.exists(), (p, q)
    if p.suffix == ".json":
        ok = read(p) == read(q)
    elif p.name.endswith(".csv.gz"):
        with gzip.open(p) as f, gzip.open(q) as g:
            ok = f.read() == g.read()
    else:
        ok = sha(p) == sha(q)
    if not ok:
        raise ValueError("Different result: " + p.name)


def reproduce(device="cpu", full=False, assemble=False):
    if not __debug__:
        raise RuntimeError("requires assertions")
    if device == "cpu":
        torch.set_num_threads(2)
    verify_sources()
    out = OUT / ("results" if assemble else "recomputed")
    out.mkdir(exist_ok=True)
    checkpoint_index(out)
    if not assemble:
        validation(out, device)
        recount(out)
        csvout(out / "split.csv", check())
        for name in ("fit", "check"):
            compare(name, out, device)
        simulation(out, device)
        all_checks(out, device)
        interventions(out, device)
    if full:
        if device != "cuda":
            raise RuntimeError("Exhaustive search uses CUDA")
        replay = OUT / "recomputed" / "teacher"
        replay.mkdir(parents=True, exist_ok=True)
        earlier(out)
        teach(replay, cap=99999)
        same(replay / "search.json", OUT / "teacher/search.json")
        with np.load(replay / "demos.npz") as a, np.load(OUT / "teacher/demos.npz") as b:
            for k, v in a.items():
                np.testing.assert_array_equal(v, b[k])
        same(out / "earlier.csv", OUT / "results/earlier.csv")
    reporting(out, device)
    legacy(out)
    from supplement import verify_extra, banks, branches

    verify_extra(out, device)
    if full:
        from supplement import advance_handover

        advance_handover(out, device)
        same(out / "extra-earlier.csv", OUT / "results/extra-earlier.csv")
        csvout(out / "extra-branches.csv", branches(banks(device), device))
        same(out / "extra-branches.csv", OUT / "results/extra-branches.csv")
    if not assemble:
        for p in sorted((OUT / "results").iterdir()):
            if (
                p.name
                in (
                    "integrity.json",
                    "earlier.csv",
                    "simulation.jsonl.gz",
                    "original.jsonl.gz",
                    "extra-branches.csv",
                    "extra-earlier.csv",
                )
                or p.suffix == ".png"
            ):
                continue
            same(p, out / p.name)
        for name in ("validation.csv", "training.csv"):
            same(OUT / name, out / name)
    print("verified", out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--search", action="store_true")
    p.add_argument(
        "--assemble",
        action="store_true",
        help="assemble derived tables without overwriting raw captures",
    )
    opts = p.parse_args()
    if opts.device == "cuda":
        with torch.cuda.stream(torch.cuda.Stream()):
            reproduce(opts.device, opts.search, opts.assemble)
    else:
        reproduce(opts.device, opts.search, opts.assemble)
