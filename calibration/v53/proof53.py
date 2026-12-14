"""Independent reconstruction from snapshots, archived episodes and immutable networks."""

import argparse, zipfile, gc, time
from common53 import *
from learn53 import generate, teacher, rank, rollout
from world53 import *
from roll53 import start
from tables53 import report, needs_more
from synchronize53 import compact_replay
from view53 import render
from skulgym.volley.core import Engine53
from threat53 import actors, predict
from plan53 import order, ARMS


def same(a, b):
    if a.suffix == ".gz":
        with gzip.open(a) as src, gzip.open(b) as dst:
            while True:
                x = src.read(1024 * 1024)
                assert x == dst.read(len(x) if x else 1), a.name
                if not x:
                    break
    else:
        assert sha(a) == sha(b), a.name


def archive():
    assert __debug__
    files = read(OUT / "v52-snapshot.json")
    verify(files)
    assert len(files) == 6854
    for n in ["timing", "supplement", "exam", "follow"]:
        s = read(OUT / (n + "-lock.json"))
        verify(s["files"])
    protocol = read(OUT / "protocol.json")
    for name, h in protocol["schedules"].items():
        assert sha(OUT / (name + "-order.json")) == h
    assert read(OUT / "exam-order.json") == order(read(CFG / "exam.json"), ARMS, 531021)
    test = read(CFG / "exam.json")
    assert len({t["hash"] for t in test}) == len(test) == 20
    history = {
        digest(q["keys"])
        for name in ("dev", "screen", "timing")
        for q in read(V52 / (name + "-order.json"))
    }
    assert not history.intersection(q["hash"] for q in test)
    assert all(
        x["legacy"] == "False"
        for x in csvread(OUT / "clusters.csv")
        if x["name"] in protocol["keys"]
    )
    for phase in ("screen", "development"):
        m = read(OUT / phase / "session.json")
        check(m)
        for t in m["trials"]:
            assert sha(OUT / phase / t["file"]) == t["sha256"]
    with zipfile.ZipFile(OUT / "SkulGym-V5.2-review.zip") as z:
        for f in (OUT / "review").glob("*.csv"):
            assert z.read(f.name) == f.read_bytes()
    print("Frozen V5.2, V5.3, raw inputs and split checks passed", flush=True)


def selections():
    gate = needs_more()
    assert gate == read(OUT / "supplement-decision.json")
    return ["development", "exam", "timing", "follow"] + (
        ["supplement"] if gate["supplement"] else []
    )


def legacy_check(dest):
    from legacy53 import run
    from flight53 import fit

    run(dest / "legacy")
    for p in (OUT / "legacy").iterdir():
        same(p, dest / "legacy" / p.name)
    fit(dest)
    for f in ("fit-geometry.csv", "fit-triggers.csv", "fit-paths.csv", "fitted.json"):
        same(OUT / f, dest / f)
    print("Independent V5.2 formulas and three development fits verified", flush=True)


@torch.no_grad()
def validate(device, save=False):
    folder = OUT / "training"
    lo, base, net = branch(device)
    if save and device != "cuda":
        raise ValueError("original samples use CUDA RNG")
    setups = {}
    for name, n in [("val", 1024), ("test", 2048)]:
        path = folder / (name + "-samples.npz")
        if save and not path.exists():
            samples = generate(n, name, device)
            np.savez_compressed(path, **{str(i): q.cpu().numpy() for i, q in enumerate(samples)})
        with np.load(path) as z:
            b = tuple(torch.tensor(z[str(i)], device=device) for i in range(len(z.files)))
        if device == "cuda":
            for x, y in zip(generate(n, name, device), b):
                assert torch.equal(x, y)
        setups[name] = b
    candidates = []
    for entry in csvread(folder / "checkpoints.csv"):
        file = folder / (entry["name"] + ".pt")
        assert sha(file) == entry["hash"]
        d = torch.load(file, map_location=device, weights_only=True)
        net.load_state_dict(d["net"])
        result = rollout(setups["val"], lo, base, net, "neural", device)
        assert result == d["metrics"] and all(int(entry[k]) == v for k, v in result.items()), (
            result,
            entry,
        )
        candidates.append(dict(name=entry["name"], **result))
    best = max(candidates, key=rank)
    chosen = read(OUT / "model/selection.json")["selected"]
    assert all(best[k] == chosen[k] for k in best)
    saved = torch.load(OUT / "model/guard.pt", map_location=device, weights_only=True)
    selected = torch.load(folder / (best["name"] + ".pt"), map_location=device, weights_only=True)[
        "net"
    ]
    for k in selected:
        assert torch.equal(saved[k], selected[k])
    net.load_state_dict(saved)
    compact = actors(True)["guard"]
    for k, w in saved.items():
        if not k.startswith("value."):
            np.testing.assert_array_equal(w.cpu().numpy(), compact[k])
    with np.load(folder / "examples.npz") as z:
        p, c = z["p"], z["z"]
        y = np.stack([predict(compact, v, t) for v, t in zip(p, c)])
        actual = (
            net(torch.tensor(p, device=device), torch.tensor(c, device=device))[0].cpu().numpy()
        )
        np.testing.assert_allclose(actual, y, atol=0.00005)
        assert not (actual.argmax(1) != y.argmax(1)).any()
    if device == "cuda":
        b = torch.load(folder / "training-bank.pt", map_location=device, weights_only=True)
        for u, v in zip(b, generate(4096, "train", device)):
            assert torch.equal(u, v)
        data = teacher(b, lo, base, device)
        with np.load(folder / "examples.npz") as z:
            for k, x in zip(("p", "z", "label", "keeper", "melee", "rule"), data):
                np.testing.assert_array_equal(z[k], x.cpu().numpy())
    for r in csvread(folder / "heldout.csv"):
        m = rollout(setups[r["split"]], lo, base, net, r["arm"], device)
        assert all(int(r[k]) == v for k, v in m.items()), (r, m)
    print("All seven checkpoints, validation, holdout and NumPy outputs match", flush=True)


@torch.no_grad()
def differential(dest):
    for phase in ("exam", "timing"):
        ts = read(OUT / phase / "session.json")["trials"]
        n = len(ts)
        for t in ts:
            s = next(stream(OUT / phase / t["file"]))["state"]
            from roll53 import spawn_class

            t["variant"] = spawn_class(t, s)
        bank = start(ts, "spawn", "cuda")
        ref = start(ts, "spawn", "cpu", "rust")
        for x, y in zip(bank, ref):
            assert torch.equal(x.cpu(), y)
        a = Volley(bank, "cuda")
        b = Volley(ref, "cpu", "rust")
        rng = torch.Generator().manual_seed(5381)
        ticks = 0
        shots = 0
        # Fixed random stream across both backends, including two-sided volleys.
        for j in range(120):
            cmd = torch.randint(9, (n,), generator=rng)
            m = a.advance(cmd.cuda())[-1]
            u = b.advance(cmd)[-1]
            ticks += int(u["elapsed"].sum())
            shots += int(u["projectiles"][:, :, :2].sum()) * 6
            for x, y in zip(a.engine.storage, b.engine.storage):
                assert torch.equal(x.cpu(), y), (phase, j)
            for k in ("log", "projectiles", "loss", "keeper_loss", "melee_loss", "clean", "won"):
                assert torch.equal(m[k].cpu(), u[k]), (phase, k, j)
        print(
            "Rust-CUDA, randomized controls",
            phase,
            ticks,
            "frames",
            shots,
            "projectiles",
            flush=True,
        )


def main(device, part):
    if not __debug__:
        raise RuntimeError("Python assertions must be enabled")
    torch.set_num_threads(2)
    dest = OUT / ("recomputed-" + device)
    dest.mkdir(exist_ok=True)
    archive()
    if part == "samples":
        validate(device, True)
        return
    if part != "reports":
        validate(device)
        if device == "cuda":
            differential(dest)
        if part == "model":
            return
        legacy_check(dest)
    gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
    report(dest, selections())
    compact_replay(device, dest)
    render(dest)
    from qualify53 import analyze

    analyze(dest)
    if (OUT / "generalization.csv").exists():
        from general53 import test

        csvout(dest / "generalization.csv", test(device))
        same(OUT / "generalization.csv", dest / "generalization.csv")
    for p in (OUT / "results").iterdir():
        same(p, dest / p.name)
    if (OUT / "coast-summary.csv").exists():
        from coast_grade53 import check_panel
        from mechanism53 import write_panel
        from dash_study53 import run as forecast_extension

        check_panel(dest)
        write_panel(dest)
        forecast_extension(dest, dest)
        for name in (
            "coast-summary.csv",
            "coast-episodes.csv",
            "coast-cancellations.csv",
            "coast-pairs.csv",
            "coast-replay.html",
            "forecast-extension.csv",
            "dash-risk.csv",
        ):
            same(OUT / name, dest / name)
    print("All action receipts, tables and full replay reconstructed", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=("cuda", "cpu"), default="cpu")
    p.add_argument("--part", choices=("full", "samples", "model", "reports"), default="full")
    a = p.parse_args()
    if a.device == "cuda":
        with torch.cuda.stream(torch.cuda.Stream()):
            main(a.device, a.part)
    else:
        main(a.device, a.part)
