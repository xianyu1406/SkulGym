"""Forecast-only model. No game client. Train and select on independent layout groups.
A positive label is a game receipt (including evasion), not inevitable damage.
"""

from basech import *
from contact_features import predict
import torch, time
from torch import nn


def checkpoint(p):
    return torch.load(p, map_location="cpu", weights_only=True)


def load(root):
    files = read(root / "corpus.json")
    a = []
    for fn, h in files.items():
        p = root / fn
        assert sha(p) == h
        with np.load(p) as data:
            a.append([data[k] for k in ("x", "y", "info", "ids")])
    return [np.concatenate(q, axis=0) for q in zip(*a)]


def metric(pred, gt):
    tp = int((pred & gt).sum())
    n = int(gt.sum())
    a = int(pred.sum())
    return dict(
        n=int(len(gt)),
        positive=n,
        alarms=a,
        tp=tp,
        precision=tp / max(1, a),
        recall=tp / max(1, n),
        f1=2 * tp / max(1, a + n),
    )


def score(p, y, vals):
    out = []
    for th in vals:
        out.append(dict(threshold=float(th), **metric(p >= th, y)))
    return max(out, key=lambda x: (x["f1"], x["precision"]))


def average_precision(x, y):
    order = np.argsort(-x, kind="stable")
    n = y[order].astype(np.float64)
    return float((n * (np.cumsum(n) / (np.arange(len(n)) + 1))).sum() / max(1, n.sum()))


def train(run, seed, x, y, valid, shiftdev, params):
    dev = params["device"]
    d = run / str(seed)
    d.mkdir(exist_ok=True)
    if (d / "best.json").exists():
        return read(d / "best.json")
    torch.manual_seed(seed)
    model = nn.Sequential(
        nn.Linear(x.size(1), 96), nn.Tanh(), nn.Linear(96, 48), nn.Tanh(), nn.Linear(48, 2)
    ).to(dev)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.008)
    lossfn = nn.BCEWithLogitsLoss(pos_weight=shiftdev.exp())
    trace = []
    start = 1
    latest = d / "last.pt"
    best = {"score": -1.0}
    if latest.exists():
        old = checkpoint(latest)
        model.load_state_dict(old["actor"])
        optimizer.load_state_dict(old["opt"])
        torch.set_rng_state(old["cpu"])
        torch.cuda.set_rng_state(old["rng"])
        trace = old["trace"]
        start = old["epoch"] + 1
        best = old["best"]
    xx, yy = valid

    def cpu():
        return {k: v.detach().cpu().numpy().copy() for k, v in model.state_dict().items()} | dict(
            shift=shiftdev.cpu().numpy()
        )

    for epoch in range(start, params["epochs"] + 1):
        model.train()
        torch.cuda.synchronize()
        tm = time.perf_counter()
        cpu0 = time.process_time()
        total = torch.zeros((), device=dev)
        for ix in torch.randperm(len(x), device=dev).split(params["batch"]):
            optimizer.zero_grad(set_to_none=True)
            loss = lossfn(model(x[ix]), y[ix])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()
            total += loss.detach() * len(ix)
        torch.cuda.synchronize()
        elapsed = time.perf_counter() - tm
        cpu_cost = time.process_time() - cpu0
        model.eval()
        with torch.no_grad():
            probs = torch.sigmoid(model(xx) - shiftdev).cpu().numpy()
        measured = [score(probs[:, j], yy[:, j], np.linspace(0.035, 0.84, 67)) for j in (0, 1)]
        combined = 0.75 * measured[0]["f1"] + 0.25 * measured[1]["f1"]
        trace.append(
            dict(
                epoch=epoch,
                loss=float(total) / len(x),
                first_f1=measured[0]["f1"],
                later_f1=measured[1]["f1"],
                score=combined,
                seconds=elapsed,
                cpu=cpu_cost,
                samples_per_second=len(x) / elapsed,
                peak_mib=torch.cuda.max_memory_allocated() / 2**20,
            )
        )
        if combined > best["score"]:
            np.savez(d / "chosen.npz", **cpu())
            best = dict(
                epoch=epoch, score=combined, seed=seed, metrics=measured, hash=sha(d / "chosen.npz")
            )
        if epoch % 4 == 0 or epoch == 1:
            np.savez(d / f"epoch-{epoch:02d}.npz", **cpu())
            csvout(d / "learning.csv", trace)
            torch.save(
                dict(
                    actor=model.state_dict(),
                    opt=optimizer.state_dict(),
                    epoch=epoch,
                    best=best,
                    cpu=torch.get_rng_state(),
                    rng=torch.cuda.get_rng_state(),
                    trace=trace,
                ),
                d / "writing.pt",
            )
            (d / "writing.pt").replace(latest)
            print(
                seed,
                epoch,
                "loss",
                round(trace[-1]["loss"], 5),
                "F1",
                *[round(k["f1"], 4) for k in measured],
                "steps/s",
                round(len(x) / elapsed),
                flush=True,
            )
    write(d / "best.json", best)
    return best


def validate(params, x):
    z = x.astype(np.float32)
    for i in (0, 2, 4):
        z = z @ params[f"{i}.weight"].T + params[f"{i}.bias"]
        if i != 4:
            z = np.tanh(z)
    return 1 / (1 + np.exp(-np.clip(z - params["shift"], -30, 30)))


def study(tag, version):
    root = LOG / "contact" / tag
    run = root / version
    run.mkdir(exist_ok=True, parents=True)
    if (run / "results.json").exists():
        raise FileExistsError(run)
    verify(read(root / "split.json")["files"])
    config = dict(
        corpus=sha(root / "corpus.json"),
        rng=[6911, 6912, 6913],
        epochs=24,
        batch=4096,
        device="cuda",
        source=sha(Path(__file__)),
        method="Select thresholds and seed on validation F1, 75 percent imminent and 25 percent next-window. No test until locked.",
    )
    if not (run / "config.json").exists():
        seal(run / "config.json", config)
    else:
        assert read(run / "config.json") == config
    x, y, meta, ids = load(root)
    assert np.isfinite(x).all() and np.isfinite(y).all()
    fold = meta[:, 0]
    # Keep both seed groups AND layouts disjoint. A later room can have
    # a different layout fold from the first room in that run. Quarantine
    # that part rather than moving any of its rows between cohorts.
    spec = read(root / "split.json")
    state = {n: runs(n) for n in spec["names"]}
    seeds = np.array([state[n][i]["seed"] for n, i in spec["ids"]], np.int64)[ids]
    pool = np.where(fold < 7, 0, np.where(fold == 7, 1, 2))
    unique, first, inv = np.unique(seeds, return_index=True, return_inverse=True)
    retained = pool == pool[first][inv]
    valid = (pool == 1) & retained
    holdout = (pool == 2) & retained
    fit = (pool == 0) & retained
    for i, j in [(fit, valid), (fit, holdout), (valid, holdout)]:
        assert not (set(seeds[i]) & set(seeds[j])) and not (set(fold[i]) & set(fold[j]))
    print("Quarantined secondary windows", int((~retained).sum()), flush=True)
    print(
        "layouts",
        [len(set(fold[i])) for i in (fit, valid, holdout)],
        "samples",
        x.shape,
        int(fit.sum()),
        int(valid.sum()),
        int(holdout.sum()),
    )
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(2)
    torch.cuda.reset_peak_memory_stats()
    t = lambda v: torch.as_tensor(v, dtype=torch.float32, device="cuda")
    xx = t(x[fit])
    yy = t(y[fit])
    shift = t(
        np.log(
            np.maximum(
                1,
                np.minimum(
                    22, 0.7 * (1 - y[fit].mean(axis=0)) / np.maximum(0.002, y[fit].mean(axis=0))
                ),
            )
        )
    )
    val = (t(x[valid]), y[valid].astype(bool))
    rows = [train(run, s, xx, yy, val, shift, config) for s in config["rng"]]
    winner = max(rows, key=lambda v: v["score"])
    if not (run / "selected.json").exists():
        seal(run / "selected.json", winner)
    assert read(run / "selected.json") == winner
    path = run / str(winner["seed"]) / "chosen.npz"
    assert sha(path) == winner["hash"]
    model = dict(np.load(path))
    test = validate(model, x[holdout])
    future = y[holdout].astype(bool)
    tab = meta[holdout]
    totals = dict(
        seed=winner["seed"],
        fit=int(fit.sum()),
        validation=int(valid.sum()),
        held=int(holdout.sum()),
        train_groups=sorted(set(int(v) for v in ids[fit])),
        validation_groups=sorted(set(int(v) for v in ids[valid])),
        quarantined=int((~retained).sum()),
        tested_groups=sorted(set(int(v) for v in ids[holdout])),
        performance=[],
    )
    for group, ix in [
        ("all", np.ones(len(test), bool)),
        ("dash_available", tab[:, 5] > 0),
        ("cast", tab[:, 6] > 0),
    ]:
        for j in (0, 1):
            obs = future[ix, j]
            a = test[ix, j] >= winner["metrics"][j]["threshold"]
            info = dict(
                group=group,
                head=j,
                method="MLP",
                ap=average_precision(test[ix, j], obs),
                **metric(a, obs),
            )
            totals["performance"].append(info)
            print(info)
        info = dict(
            group=group, head=0, method="incumbent_alarm", **metric(tab[ix, 3] > 0, future[ix, 0])
        )
        print(info)
        totals["performance"].append(info)
    np.savez_compressed(run / "test.npz", value=test, actual=future, meta=tab, ids=ids[holdout])
    seal(run / "results.json", totals)


if __name__ == "__main__":
    study(*sys.argv[1:])
