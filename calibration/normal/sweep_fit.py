"""Train a conditional overlap predictor. Freeze before any holdout scoring.
No in-client training; the exported NumPy layers are inference only.
"""

from basech import *
from forecast import forward
from sweep_space import ACTIONS, ENDS
from fit_contact import vocab_of, ap, pr, assess
import numpy as np
import torch
from torch import nn
from time import perf_counter


def load(src, spec, folds):
    rows = []
    for data in spec:
        if data["fold"] not in folds or data["n"] == 0:
            continue
        f = src / data["file"]
        assert sha(f) == data["sha"]
        with np.load(f, allow_pickle=False) as z:
            rows.append((z["x"], z["tags"], z["impact"], z["delay"]))
    return tuple(np.concatenate(a) for a in zip(*rows, strict=True))


def encode(data, meta):
    x, tags, y, delay = data
    table = meta["vocab"]
    eye = np.eye(len(table) + 1, dtype=np.float32)
    out = [x]
    for k, (lo, hi) in enumerate(meta["ranges"]):
        codes = np.array([table.get(str(k) + ":" + v, 0) for v in tags[:, k].tolist()])
        out.append(eye[codes, lo:hi])
    z = np.concatenate(out, axis=1).astype(np.float32)
    assert np.isfinite(z).all()
    return z, y.astype(np.float32), delay


def performance(y, p):
    return [ap(y[:, :, h].flatten(), p[:, :, h].flatten()) or 0.0 for h in range(len(ENDS))]


def scored(y, p, delays, thresholds):
    grids = [
        assess(y[:, :, j].ravel(), p[:, :, j].ravel(), thresholds[j]) for j in range(len(ENDS))
    ]
    positive = y[:, :, :2].max((1, 2)) > 0
    varied = positive & (y[:, :, :2].max(2).min(1) == 0)
    order = p[:, :, :2].max(2).argmin(1)
    select = y[np.arange(len(y)), order, :2].max(1)
    return dict(
        intervals=grids,
        rows=len(y),
        at_risk=int(positive.sum()),
        contrasts=int(varied.sum()),
        predicted_overlap=float(select[varied].mean()) if varied.any() else None,
        all_options=float(y[varied, :, :2].max(2).mean()) if varied.any() else None,
        stationary=float(y[varied, 0, :2].max(1).mean()) if varied.any() else None,
        observed_contact=assess(
            (delays <= 13).astype(float), p[:, 0, :2].max(1), min(thresholds[:2])
        ),
    )


def run(label, src, nseeds=3, epochs=28):
    if sys.platform == "win32":
        import subprocess

        who = subprocess.run(
            ["tasklist.exe", "/FI", "IMAGENAME eq Skul.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if b'"skul.exe"' in who.stdout.lower():
            raise RuntimeError("isolate learning from the real client")
    assert torch.cuda.is_available()
    start = perf_counter()
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.cuda.reset_peak_memory_stats()
    root = LOG / "sweep" / src
    plan = read(root / "plan.json")
    verify(plan["sources"])
    spec = read(root / "index.json")
    roles = plan["roles"]
    splits = {
        tag: sorted({p["seed"] for p in spec if p["fold"] in codes}) for tag, codes in roles.items()
    }
    assert all(
        not (set(a) & set(b))
        for name, a in splits.items()
        for other, b in splits.items()
        if name != other
    )
    seeds = [72951 + 3019 * j for j in range(nseeds)]
    folder = LOG / "sweep" / label
    folder.mkdir(parents=True, exist_ok=False)
    seal(
        folder / "spec.json",
        dict(
            roles=splits,
            seeds=seeds,
            epochs=epochs,
            goal="AP per interval pooled across actions; validation weights .28/.52/.20; F0.65 threshold",
            target="overlap with recorded rectangular sweeps. Actor response assumed fixed. No reward or survival claim.",
            scripts=manifest(
                [
                    BASE / "sweep_space.py",
                    Path(__file__),
                    BASE / "fit_contact.py",
                    root / "index.json",
                    root / "plan.json",
                ]
            ),
        ),
    )
    tr = load(root, spec, roles["train"])
    meta = vocab_of(tr[1])
    width = tr[0].shape[1]
    train_x, train_y, _ = encode(tr, meta)
    valid_x, valid_y, vd = encode(load(root, spec, roles["validation"]), meta)
    x = torch.from_numpy(train_x).cuda()
    y = torch.from_numpy(train_y).cuda()
    xv = torch.from_numpy(valid_x).cuda()
    weights = torch.tensor([12.0, 8.0, 5.0], device="cuda")
    bias = weights.log()
    criterion = nn.BCEWithLogitsLoss(pos_weight=weights)
    print("READY", x.shape, len(xv), y.sum((0, 1)).tolist(), flush=True)
    meta.update(
        numeric=width, actions=list(ACTIONS), ends=list(ENDS), dim=x.shape[1], version=label
    )
    history = []
    batchsize = 2048
    torch.cuda.synchronize()
    prepared = perf_counter() - start
    for seed in seeds:
        torch.manual_seed(seed)
        net = nn.Sequential(
            nn.Linear(x.shape[1], 96),
            nn.ReLU(),
            nn.Linear(96, 64),
            nn.ReLU(),
            nn.Linear(64, len(ACTIONS) * len(ENDS)),
        ).cuda()
        optim = torch.optim.AdamW(net.parameters(), lr=0.0032, weight_decay=0.001)
        for epoch in range(1, epochs + 1):
            loss_sum = torch.zeros((), device="cuda")
            net.train()
            torch.cuda.synchronize()
            begin = perf_counter()
            for subset in torch.randperm(len(x), device="cuda").split(batchsize):
                features = x[subset]
                features[:, width:] *= torch.rand(len(subset), 1, device="cuda") > 0.125
                logits = net(features).view(-1, len(ACTIONS), len(ENDS))
                loss = criterion(logits, y[subset])
                optim.zero_grad(set_to_none=True)
                loss.backward()
                optim.step()
                loss_sum += loss.detach() * len(subset)
            torch.cuda.synchronize()
            elapsed = perf_counter() - begin
            net.eval()
            with torch.no_grad():
                p = torch.sigmoid(net(xv).view(-1, len(ACTIONS), len(ENDS)) - bias).cpu().numpy()
            values = performance(valid_y, p)
            quality = float(np.dot([0.28, 0.52, 0.20], values))
            record = {}
            for i in range(3):
                record[f"w{i}"] = net[2 * i].weight.detach().cpu().numpy().T.copy()
                record[f"b{i}"] = net[2 * i].bias.detach().cpu().numpy().copy()
            record["b2"] -= np.tile(bias.cpu().numpy(), len(ACTIONS))
            file = folder / f"{seed}-{epoch:02d}.npz"
            np.savez_compressed(file, **record)
            if epoch == 1 or epoch == epochs:
                np.testing.assert_allclose(
                    forward(valid_x, record).reshape(p.shape), p, rtol=1e-4, atol=1.1e-5
                )
            step = dict(
                seed=seed,
                epoch=epoch,
                loss=loss_sum.item() / len(x),
                score=quality,
                ap06=values[0],
                ap13=values[1],
                ap24=values[2],
                seconds=elapsed,
                rate=len(x) / elapsed,
                weight=file.name,
                sha=sha(file),
            )
            history.append(step)
            with (folder / "training.jsonl").open("a", encoding="utf8") as out:
                out.write(typed(step) + "\n")
            if epoch in (1, epochs) or epoch % 7 == 0:
                print(typed(step), flush=True)
    csvout(folder / "curve.csv", history)
    chosen = max(history, key=lambda r: r["score"])
    with np.load(folder / chosen["weight"], allow_pickle=False) as data:
        net = dict(data)
    p = forward(valid_x, net).reshape(valid_y.shape)
    thresholds = []
    for j in range(len(ENDS)):
        a = valid_y[:, :, j].ravel()
        b = p[:, :, j].ravel()

        def merit(cut):
            r = pr(a, b, cut)
            precision, recall = r["precision"], r["recall"]
            b2 = 0.65**2
            return (1 + b2) * precision * recall / max(0.000001, b2 * precision + recall)

        thresholds.append(float(max(np.linspace(0.06, 0.93, 88), key=lambda v: (merit(v), v))))
    meta.update(best=chosen, thresholds=thresholds, validation=scored(valid_y, p, vd, thresholds))
    seal(folder / "frozen.json", meta)
    # Open final split only after selection has been committed to disk.
    ht, hy, hd = encode(load(root, spec, roles["hold"]), meta)
    pred = forward(ht, net).reshape(hy.shape)
    np.savez_compressed(folder / "hold.npz", predictions=pred, target=hy, observed=hd)
    dur = sum(r["seconds"] for r in history)
    outcome = dict(
        device=torch.cuda.get_device_name(),
        memory_allocated=torch.cuda.max_memory_allocated(),
        memory_reserved=torch.cuda.max_memory_reserved(),
        training_seconds=dur,
        setup_seconds=prepared,
        wall_s=perf_counter() - start,
        training_samples=len(x),
        validation_samples=len(valid_x),
        sample_visits=len(x) * len(history),
        samples_s=len(x) * len(history) / dur,
        hold=scored(hy, pred, hd, thresholds),
        seal=sha(folder / "frozen.json"),
    )
    seal(folder / "metrics.json", outcome)
    print(typed(outcome), flush=True)


if __name__ == "__main__":
    run(*sys.argv[1:3])
