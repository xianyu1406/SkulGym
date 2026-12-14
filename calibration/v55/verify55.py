"""Offline replay from frozen policy snapshots and raw telemetry. Never imports the live driver."""

from common55 import *
import argparse, subprocess
from score55 import aggregate, LIVE
from replay55 import render
from cohort55 import SURVEYS, profiles, split
from register55 import protocol, sets
from checkstream55 import validate_phase


def equal(a, b):
    if a.suffix == ".gz":
        with gzip.open(a) as x, gzip.open(b) as y:
            while True:
                block = x.read(1048576)
                other = y.read(1048576)
                assert block == other, a
                if not block:
                    break
    else:
        assert sha(a) == sha(b), a


def base(dest):
    old = read(OUT / "v54-snapshot.json")
    assert len(old) == 8945
    verify(old)
    assert read(CFG / "exam.json") == protocol("student")
    assert split() == {k: [tuple(r) for r in v] for k, v in read(CFG / "cohorts.json").items()}
    data, params = profiles()
    csvout(dest / "profiles.csv", data)
    equal(dest / "profiles.csv", CFG / "profiles.csv")
    assert params == read(CFG / "profiles.json")
    for name, rows in sets("student").items():
        lock = read(OUT / (name + "-lock.json"))
        assert lock["protocol"] == protocol("student") | dict(panel=name)
        assert rows == read(OUT / (name + "-order.json"))
        for rel, h in lock["files"].items():
            item = ROOT / rel
            if item.parent == PKG:
                item = OUT / "versions" / name / item.name
            assert sha(item) == h, item
    from relock55 import replacement

    for name, rows, criteria in replacement():
        seal = read(OUT / (name + "-lock.json"))
        assert criteria == seal["protocol"] and read(OUT / (name + "-order.json")) == rows
        for rel, h in seal["files"].items():
            item = ROOT / rel
            if item.parent == PKG:
                item = OUT / "versions" / name / item.name
            assert sha(item) == h, item
    assert not any((OUT / v / "session.json").exists() for v in ["S", "T"])
    files = sorted(OUT.glob("*/session.json"))
    assert {f.parent.name for f in files} == set(SURVEYS) | set(LIVE)
    from confirm55 import fresh, pilots

    assert read(OUT / "F-order.json") == fresh()
    for phase in LIVE:
        if phase in ("P0", "P1", "P2"):
            assert read(OUT / (phase + "-order.json")) == pilots()
        if phase == "N":
            assert read(OUT / "N-order.json") == [
                x for x in read(OUT / "S1-order.json") if x["arm"] == "near"
            ]
        if phase == "L":
            assert read(OUT / "L-order.json") == read(OUT / "T1-order.json")
    for f in files:
        d = read(f)
        check(d)
        assert d["build"] == "20492693" and d["version"] == "v1.09.02.3a3"
        for t in d["trials"]:
            assert sha(f.parent / t["file"]) == t["sha256"]
    print(
        "V5.4 digests, trial assignments, checkpoints and isolation verified",
        len(files),
        "sessions",
        flush=True,
    )


def learned(dest, gpu):
    from learn55 import generate, evaluate, rank, SEEDS, model, torch

    torch.set_num_threads(2)
    folder = OUT / "learning"
    sets = generate()
    for name, data in sets.items():
        assert data == read(folder / (name + ".json"))
    records = read(folder / "selection.json")
    board = []
    for seed in SEEDS:
        for idx in range(40, 401, 40):
            pt = folder / str(seed) / ("step-%04d.pt" % idx)
            state = torch.load(pt, map_location="cpu", weights_only=True)
            record = state["stats"][-1]
            assert (
                record["seed"] == seed
                and record["step"] == idx
                and "opt" in state
                and "gpu" in state
            )
            board.append(record)
            if record == records["chosen"]:
                assert sha(pt) == records["checkpoint"]
                with np.load(CFG / "student.npz") as net:
                    for key, value in state["state"].items():
                        np.testing.assert_array_equal(net[key], value.numpy())
    assert min(board, key=rank) == records["chosen"]
    assert sha(CFG / "student.npz") == records["student"]
    with np.load(CFG / "critic.npz") as pack:
        for k, x in torch.load(
            V54 / "critic/critic.pt", map_location="cpu", weights_only=True
        ).items():
            np.testing.assert_array_equal(x.numpy(), pack[k])
    csvout(dest / "curve.csv", board)
    equal(folder / "curve.csv", dest / "curve.csv")
    csvout(dest / "test.csv", evaluate(folder, "cpu"))
    equal(folder / "test.csv", dest / "test.csv")
    if gpu:
        from fork55 import validate

        with torch.no_grad(), torch.cuda.stream(torch.cuda.Stream()):
            validate()
    print(
        "Learning splits, all saved training states, selected weights and test scores verified",
        flush=True,
    )


def replay(dest):
    import os
    from concurrent.futures import ThreadPoolExecutor

    def reconstruct(phase):
        cmd = [sys.executable, "-B", "-u", str(PKG / "checkstream55.py"), phase]
        return subprocess.check_output(
            cmd,
            cwd=ROOT,
            env=dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"),
            encoding="utf8",
        )

    with ThreadPoolExecutor(max_workers=3) as workers:
        for report in workers.map(reconstruct, (*SURVEYS, *LIVE)):
            print(report.rstrip(), flush=True)
    from historical55 import audit

    audit(dest)
    for name in ("prior.csv", "prior-waves.csv"):
        equal(OUT / name, dest / name)
    aggregate(dest)
    from analysis55 import secondary

    secondary(dest)
    render(dest)
    from pair55 import matched

    matched(dest, "two-room.html")
    for p in (OUT / "results").iterdir():
        if p.suffix in (".csv", ".html", ".gz", ".json"):
            equal(p, dest / p.name)
    print(
        "All episode ledgers, assignments, independent metrics and replay bytes matched.",
        flush=True,
    )


def run(dev, section):
    dest = OUT / ("recomputed-" + dev)
    dest.mkdir(exist_ok=True)
    base(dest)
    if section in ("all", "simulation"):
        learned(dest, dev == "cuda")
        from course55 import run as terrain

        terrain(dest, True, dev == "cuda")
        for n in ("terrain.csv", "takeoffs.csv"):
            equal(dest / n, OUT / n)
    if section in ("all", "trials"):
        replay(dest)
    print("SkulGym V5.5 verification passed.", dev, section, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions are required")
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--section", choices=("all", "simulation", "trials"), default="all")
    opt = p.parse_args()
    run(opt.device, opt.section)
