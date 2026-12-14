"""Train a small observation-only PyTorch contact forecast in an isolated CUDA pass.
Training, model selection, threshold selection and final assessment use distinct seed groups.
Metrics are prediction scores on the recorded policy, not counterfactual avoidance rates.
"""

from basech import *
import gc, math, time
import torch
from torch import nn
import numpy as np
from forecast import HEADS, forward
from collections import Counter


def arrays(dir, records, folds):
    data = []
    for r in records:
        if r["fold"] not in folds or not r["rows"]:
            continue
        p = dir / r["file"]
        assert sha(p) == r["hash"]
        with np.load(p, allow_pickle=False) as z:
            data.append((z["x"], z["categories"], z["delay"], z["prior"]))
    return tuple(np.concatenate(v) for v in zip(*data, strict=True))


def vocab_of(tags):
    vocab = {}
    ranges = []
    for k in range(3):
        base = len(vocab) + 1
        counts = Counter(tags[:, k].tolist())
        for name, support in sorted(counts.items()):
            if support >= 65:
                vocab[str(k) + ":" + name] = len(vocab) + 1
        ranges.append([base, len(vocab) + 1])
    return dict(vocab=vocab, ranges=ranges)


def encode(data, meta):
    x, tags, y, ref = data
    out = [torch.from_numpy(x).to("cuda", non_blocking=True)]
    unseen = None
    for k, (lo, hi) in enumerate(meta["ranges"]):
        vocab = meta["vocab"]
        ids = np.array(
            [vocab.get(str(k) + ":" + v, 0) for v in tags[:, k].tolist()], dtype=np.int64
        )
        eye = torch.eye(len(vocab) + 1, device="cuda")
        enc = eye[torch.from_numpy(ids).cuda(), lo:hi]
        out.append(enc)
        if k == 2:
            unseen = ids == 0
    x = torch.cat(out, dim=1)
    y = torch.from_numpy((y[:, None] <= np.array(HEADS)[None, :]).astype(np.float32)).cuda()
    assert torch.isfinite(x).all()
    return x, y, ref, unseen


def ap(y, p):
    p = np.asarray(p)
    y = np.asarray(y, dtype=np.float64)
    if not np.sum(y):
        return None
    order = np.argsort(-p, kind="stable")
    hits = np.cumsum(y[order])
    stop = np.r_[np.nonzero(np.diff(p[order]))[0], len(p) - 1]
    return float((hits[stop] / (stop + 1) * np.diff(np.r_[0, hits[stop]])).sum() / hits[-1])


def pr(y, p, t):
    z = p >= t
    positives = int(y.sum())
    n = int(z.sum())
    true = int(y[z].sum())
    return dict(
        n=len(y),
        positive=positives,
        alerts=n,
        tp=true,
        precision=true / max(1, n),
        recall=true / max(1, positives),
        f1=2 * true / max(1, n + positives),
    )


def assess(y, p, threshold):
    return dict(
        **pr(y, p, threshold),
        average_precision=ap(y, p),
        brier=float(np.mean(np.square(y - p))) if len(p) else None,
    )


def step_score(y, p):
    # Selection rewards precision at short lead and recall before a commitment.
    return sum(weight * (ap(y[:, h], p[:, h]) or 0) for h, weight in enumerate((0.18, 0.56, 0.26)))


def fit_job(src, dest, nseeds=3, epochs=22):
    assert torch.cuda.is_available()
    from time import perf_counter

    start = perf_counter()
    torch.set_num_threads(2)
    torch.cuda.reset_peak_memory_stats()
    log = LOG / "cast" / dest
    log.mkdir(exist_ok=False, parents=True)
    origin = LOG / "cast" / src
    dataset = read(origin / "summary.json")
    groups = read(origin / "plan.json")["roles"]
    keys = {k: set(v["seed"] for v in dataset if v["fold"] in folds) for k, folds in groups.items()}
    assert all(not keys[a] & keys[b] for a in keys for b in keys if a != b)
    seeds = [97731 + 2037 * j for j in range(nseeds)]
    seal(
        log / "plan.json",
        dict(
            seeds=seeds,
            roles={k: sorted(v) for k, v in keys.items()},
            heads=HEADS,
            epochs=epochs,
            input_hash=sha(origin / "summary.json"),
            source=manifest([Path(__file__), BASE / "forecast.py"]),
            decision="mean AP (18,56,26%) on development. Freeze before final hold. Evaluate all attempts including unsuccessful starts.",
            input=src,
            description="No action imitation. Predict observed actor contact conditional on behavior, including hit, evaded and shield. Actor-level decisions with no contact considered negatives. Unseen and environmental damage excluded from link labels.",
        ),
    )
    train = arrays(origin, dataset, groups["train"])
    info = vocab_of(train[1])
    x, y, _, _ = encode(train, info)
    del train
    gc.collect()
    val = encode(arrays(origin, dataset, groups["dev"]), info)
    val_true = val[1].cpu().numpy()
    dim = x.shape[1]
    info.update(dim=int(dim), heads=list(HEADS), version=dest)
    print("fit", x.shape, y.sum(0).tolist(), "dev", val[0].shape, val_true.sum(0), flush=True)
    weight = torch.tensor([8.0, 5.0, 3.0], device="cuda")
    criterion = nn.BCEWithLogitsLoss(pos_weight=weight)
    bias = weight.log()
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.cuda.synchronize()
    prep = perf_counter() - start
    began = perf_counter()
    history = []
    selected = []
    seen = 0
    for seed in seeds:
        torch.manual_seed(seed)
        net = nn.Sequential(
            nn.Linear(dim, 64), nn.ReLU(), nn.Linear(64, 48), nn.ReLU(), nn.Linear(48, len(HEADS))
        ).cuda()
        optimizer = torch.optim.AdamW(net.parameters(), lr=0.0035, weight_decay=0.001)
        best = -1
        for epoch in range(1, epochs + 1):
            net.train()
            total = torch.zeros((), device="cuda")
            torch.cuda.synchronize()
            t = perf_counter()
            for idx in torch.randperm(len(x), device="cuda").split(4096):
                z = x[idx]
                w = y[idx]
                # Hide categories stochastically while retaining relative geometry.
                if epoch:
                    z[:, 48:] *= torch.rand((len(z), 1), device="cuda") > 0.12
                loss = criterion(net(z), w)
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                optimizer.step()
                total += loss.detach() * len(idx)
                seen += len(idx)
            torch.cuda.synchronize()
            train_s = perf_counter() - t
            net.eval()
            with torch.no_grad():
                p = torch.sigmoid(net(val[0]) - bias).cpu().numpy()
            score = step_score(val_true, p)
            params = {}
            for i in range(3):
                params[f"w{i}"] = net[2 * i].weight.detach().cpu().numpy().T.copy()
                params[f"b{i}"] = net[2 * i].bias.detach().cpu().numpy().copy()
            params["b2"] -= bias.cpu().numpy()
            file = f"{seed}-{epoch:02d}.npz"
            np.savez_compressed(log / file, **params)
            row = dict(
                seed=seed,
                epoch=epoch,
                loss=float(total) / len(x),
                val_score=score,
                ap10=ap(val_true[:, 1], p[:, 1]),
                seconds=train_s,
                weight=file,
                sha=sha(log / file),
            )
            history.append(row)
            with (log / "train.jsonl").open("a", encoding="utf8") as f:
                f.write(typed(row) + "\n")
            if score > best:
                best = score
                pick = row
            if epoch % 5 == 0 or epoch == 1 or epoch == epochs:
                print(typed(row), flush=True)
        selected.append(pick)
    csvout(log / "curve.csv", history)
    best = max(selected, key=lambda q: q["val_score"])
    with np.load(log / best["weight"], allow_pickle=False) as z:
        weights = dict(z)
    pred = forward(val[0].cpu().numpy(), weights)
    thresholds = []
    scores = []
    for h, lead in enumerate(HEADS):
        pts = np.linspace(0.04, 0.95, 92)
        scores0 = [pr(val_true[:, h], pred[:, h], u) for u in pts]
        f = lambda m: (
            1.49 * m["precision"] * m["recall"] / max(0.00001, 0.49 * m["precision"] + m["recall"])
        )
        k = max(range(len(pts)), key=lambda j: (f(scores0[j]), j))
        thresholds.append(float(pts[k]))
        scores.append(assess(val_true[:, h], pred[:, h], pts[k]))
    prep_done = perf_counter() - began
    info.update(thresholds=thresholds, selected=selected, best=best, validation=scores)
    seal(log / "frozen.json", info)
    # Hold-out arrays are first opened after the checkpoint and decision thresholds are frozen.
    held = encode(arrays(origin, dataset, groups["hold"]), info)
    X = held[0].cpu().numpy()
    targets = held[1].cpu().numpy()
    est = forward(X, weights)
    ref = held[2]
    unseen = held[3]
    grades = []
    for h, lead in enumerate(HEADS):
        y = targets[:, h]
        p = est[:, h]
        current = (ref <= lead).astype(float)
        grades.append(
            dict(
                ticks=lead,
                trained=assess(y, p, thresholds[h]),
                legacy_alert=pr(y, current, 0.5),
                new_pair=assess(y[unseen], p[unseen], thresholds[h]),
            )
        )
    np.savez_compressed(log / "hold.npz", target=targets, p=est, prior=ref, unseen=unseen)
    result = dict(
        device=torch.cuda.get_device_name(),
        memory=int(torch.cuda.max_memory_allocated()),
        prepare=prep,
        total=perf_counter() - start,
        training=sum(r["seconds"] for r in history),
        throughput=seen / sum(r["seconds"] for r in history),
        end_to_end_fit=prep_done,
        examples=seen,
        hold=grades,
        train=len(x),
        dev=len(pred),
        test=len(est),
        freeze=sha(log / "frozen.json"),
    )
    seal(log / "results.json", result)
    print("best", best)
    print("metrics", typed(result))


if __name__ == "__main__":
    fit_job(*sys.argv[1:])
