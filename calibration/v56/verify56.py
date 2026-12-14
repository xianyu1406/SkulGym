"""Single offline entry point. No client launch and no access to any live profile."""

from common56 import *
import argparse, os, subprocess
from concurrent.futures import ThreadPoolExecutor
from allocation56 import MAIN, SURVEYS, design
from select56 import assignments, selection
from report56 import results
from replaystats56 import build as timing
from diagnostics56 import summarize
from amend56 import amend
from history56 import audit
from proof_history56 import verify_old
from local56 import collect


def same(a, b):
    if a.suffix == ".gz":
        with gzip.open(a) as x, gzip.open(b) as y:
            while True:
                got = x.read(1 << 19)
                assert got == y.read(1 << 19), a
                if not got:
                    break
    else:
        assert sha(a) == sha(b), a


def check_tree(a, b):
    entries = [q for q in a.rglob("*") if q.is_file()]
    for q in entries:
        same(q, b / q.relative_to(a))
    print(a.name, len(entries), "files agree", flush=True)


def base():
    original = read(OUT / "v55-snapshot.json")
    assert len(original) == 10148
    verify(original)
    phases = read(OUT / "panels.json")
    from extra56 import additional
    from safety56 import risk_only
    from strict56 import build_strict

    assert read(OUT / "strict-order.json") == build_strict()
    assert read(OUT / "novelchain-order.json") == additional()
    assert read(OUT / "safety-order.json") == risk_only()
    assert read(OUT / "novelchain-lock.json")["time"] < read(OUT / "blind/session.json")["started"]
    manifests = sorted(OUT.glob("*/session.json"))
    assert {p.parent.name for p in manifests} == set(SURVEYS) | set(phases)
    for m in manifests:
        data = read(m)
        check(data)
        phase = m.parent.name
        lock = OUT / (phase + "-lock.json")
        assert data["lock"] == sha(lock)
        for path, h in read(lock)["files"].items():
            q = ROOT / path
            archived = OUT / "versions" / phase / q.name
            if q.parent == PKG and archived.exists():
                q = archived
            assert sha(q) == h, q
    assert read(CFG / "cohorts.json") == {k: [list(v) for v in g] for k, g in design().items()}
    assert read(CFG / "winner.json") == selection(csvread(OUT / "development/episodes.csv")[16:])
    for name, plan in assignments(
        read(CFG / "cohorts.json"), read(CFG / "winner.json")["candidate"]
    ).items():
        assert plan == read(OUT / (name + "-order.json"))
    print("Prior release, allocation, version and save protection checks passed.", flush=True)
    return phases


def history(dest):
    p = dest / "history"
    audit(p)
    summarize(p)
    timing(p)
    amend(p)
    verify_old(p)
    check_tree(OUT / "history", p)
    collect(p, dest)
    same(OUT / "local.csv", dest / "local.csv")


def local(dest, dev):
    from branch56 import run

    if not (dest / "local.csv").exists():
        collect(OUT / "history", dest)
        same(OUT / "local.csv", dest / "local.csv")
    run(dest, dev)
    same(OUT / "counterfactuals.csv", dest / "counterfactuals.csv")
    with np.load(dest / "branches.npz") as a, np.load(OUT / "branches.npz") as b:
        np.testing.assert_allclose(a["metrics"], b["metrics"], rtol=1.0e-11, atol=1.0e-11)


def check_live(dest, phases):
    def check_phase(p):
        return subprocess.check_output(
            [sys.executable, "-B", "-u", str(PKG / "checkstream56.py"), p],
            cwd=ROOT,
            env=dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"),
            encoding="utf8",
        )

    with ThreadPoolExecutor(max_workers=3) as pool:
        for line in pool.map(check_phase, [*SURVEYS, *phases]):
            print(line.strip(), flush=True)
    results(dest / "results", phases)
    check_tree(OUT / "results", dest / "results")
    dev = [r for r in csvread(dest / "results/episodes.csv") if r["phase"] == "dev"]
    assert selection(dev) == read(CFG / "winner.json")
    print("All registered runs and episode/replay evidence matched.", flush=True)


def verify_all(device, section):
    if not __debug__:
        raise ValueError("enable assertions")
    dest = OUT / ("recomputed-" + device)
    dest.mkdir(exist_ok=True)
    phases = base()
    if section in ("all", "history"):
        history(dest)
    if section in ("all", "trials"):
        check_live(dest, phases)
    if section in ("all", "branches"):
        local(dest, device)
    print("SkulGym V5.6 verification passed.", device, section)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--section", choices=["all", "history", "trials", "branches"], default="all")
    args = p.parse_args()
    verify_all(args.device, args.section)
