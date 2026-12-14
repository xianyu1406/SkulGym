"""Seal, replay and tensor-level checks. No client launch, training or reselection."""

from common52 import *
import zipfile, torch, numpy as np, argparse
from eval52 import benchmark, SetActor, baseline, banks, combine, Mob, evaluate, summary, rank
from independent52 import parity
from report52 import run
from simulate52 import physical


def equal(a, b):
    if a.suffix == ".gz":
        with gzip.open(a) as f, gzip.open(b) as g:
            while True:
                x = f.read(1 << 20)
                if x != g.read(1 << 20):
                    raise ValueError("stream difference " + a.name)
                if not x:
                    break
    elif sha(a) != sha(b):
        raise ValueError("mismatch " + a.name)


def verify_old():
    old = read(OUT / "v511-snapshot.json")
    assert len(old) == 6204
    verify(old)
    with zipfile.ZipFile(OUT / "SkulGym-V5.1.1-review.zip") as z:
        for f in (OUT / "review").glob("*.csv"):
            assert z.read(f.name) == f.read_bytes()
    print("original project and review verified", flush=True)
    for key in ("exam", "timing"):
        verify(read(OUT / (key + "-lock.json"))["files"])
    protocol = read(OUT / "protocol.json")
    assert all(
        sha(p) == protocol["hashes"][k]
        for k, p in [
            ("config", CFG / "exam.json"),
            ("order", OUT / "exam-order.json"),
            ("screen", OUT / "screen/session.json"),
        ]
    )
    assert not set(q["name"] for q in read(CFG / "exam.json")) & set(
        q["name"] for q in read(OUT / "dev-order.json")
    )
    used = set()
    for part in ["train", "val", "test"]:
        for pool in read(CFG / (part + ".json")).values():
            for c in pool:
                mark = (tuple((a["x"], a["phase"], a["hp"]) for a in c["actors"]), tuple(c["keys"]))
                assert mark not in used
                used.add(mark)
    print(len(used), "synthetic start definitions", flush=True)


@torch.no_grad()
def checkpoints(dest, device):
    chosen = read(OUT / "model/selection.json")["best"]
    b = combine(list(banks("val", device).values()))
    e = Mob(n=len(b[0]), bank=b, auto=False, device=device)
    lo = baseline(device)
    results = []
    for row in csvread(OUT / "training/checkpoints.csv"):
        p = OUT / "training" / (row["stage"] + ".pt")
        assert sha(p) == row["sha"]
        d = torch.load(p, map_location=device, weights_only=True)
        net = SetActor().to(device)
        net.load_state_dict(d["net"])
        data, _ = evaluate(e, lo, "all", net)
        stats = summary(data)
        assert all(float(v) == float(row[k]) for k, v in stats.items()), (row, stats)
        results.append(dict(stage=row["stage"], **stats))
        if row["stage"] == chosen["stage"]:
            export = torch.load(OUT / "model/selected.pt", map_location=device, weights_only=True)
            with np.load(OUT / "model/selected.npz") as npz:
                for k, w in d["net"].items():
                    assert torch.equal(export[k], w)
                    if not k.startswith("critic."):
                        np.testing.assert_array_equal(npz[k], w.cpu().numpy())
    assert max(results, key=rank)["stage"] == chosen["stage"]
    print("all", len(results), "checkpoints and selected model verified", flush=True)
    parity(device)
    for name in ("val", "test"):
        benchmark(name, device, dest, name == "test")
        for ext in ("-rollouts.csv", "-scores.csv"):
            equal(OUT / (name + ext), dest / (name + ext))


def cuda_proof(dest):
    from teacher52 import run as demo
    from skulgym.mob import Engine

    demo(dest, "cuda")
    equal(OUT / "search.csv", dest / "search.csv")
    for name in ("teacher.npz", "snapshots.npz"):
        with np.load(OUT / name) as src, np.load(dest / name) as other:
            for k in src.files:
                np.testing.assert_array_equal(src[k], other[k])
    print("all development snapshots and labels verified")
    count = 0
    for name in ("exam", "timing"):
        plan = read(OUT / (name + "-order.json"))
        engines = [
            Engine(len(plan), dev, b, repeat=4, capacity=8)
            for dev, b in [("cpu", "rust"), ("cuda", "warp")]
        ]
        for e in engines:
            e.load(physical(plan, e.device, backend=e.backend))
        traces = [r for r in lines(OUT / "results/simulation.jsonl.gz") if r["phase"] == name]
        for j in range(max(len(t["decisions"]) for t in traces)):
            a = torch.tensor(
                [t["decisions"][j]["code"] if j < len(t["decisions"]) else 0 for t in traces]
            )
            b = torch.tensor([min(4, max(0, len(t["frames"]) - j * 4)) for t in traces])
            x, y = [e.tick(a.to(e.device), b.to(e.device)) for e in engines]
            assert torch.equal(x, y.cpu()), (name, j)
            for l, r in zip(engines[0].save(), engines[1].save()):
                assert torch.equal(l, r.cpu())
            count += int(b.sum())
    print("Rust and CUDA aligned for", count, "physical ticks and all state words", flush=True)


def proof(device="cpu", mode="full"):
    if not __debug__:
        raise RuntimeError("Python assertions must be enabled")
    if device == "cpu":
        torch.set_num_threads(2)
    dest = OUT / ("recomputed-" + device)
    dest.mkdir(exist_ok=True)
    verify_old()
    if mode != "reports":
        checkpoints(dest, device)
    if mode == "checkpoints":
        return
    if device == "cuda":
        cuda_proof(dest)
    run(dest, device)
    from evidence52 import build

    build(dest)
    for f in (OUT / "results").iterdir():
        if f.suffix in (".png", ".svg"):
            continue
        equal(f, dest / f.name)
    print("All tables, live events, timelines and simulation results reproduced", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=["cuda", "cpu"], default="cpu")
    p.add_argument("--mode", choices=["full", "reports", "checkpoints"], default="full")
    a = p.parse_args()
    if a.device == "cuda":
        with torch.cuda.stream(torch.cuda.Stream()):
            proof(a.device, a.mode)
    else:
        proof(a.device, a.mode)
