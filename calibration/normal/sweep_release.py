"""Freeze the real-time inference interface. The gate uses validation only."""

from basech import *
import numpy as np
from forecast import forward
from sweep_guard import SweepModel
from sweep_timeguard import TimeModel
from control_replay import hide
from control55 import observed
from arena_lab import read_zone
from chapter import guard


def validate(model, data, r):
    v = runs(r["batch"])[r["id"]]
    f = batch(r["batch"]) / v["file"]
    assert sha(f) == r["raw"]
    with np.load(data, allow_pickle=False) as z:
        x, tags, times, ids = z["x"], z["tags"], z["time"], z["actor"]
    meta = model.meta
    test = np.zeros((len(x), meta["dim"]), np.float32)
    test[:, : x.shape[1]] = x
    offset = x.shape[1]
    for i, (lo, hi) in enumerate(meta["ranges"]):
        vocab = {s[2:]: code for s, code in meta["vocab"].items() if s.startswith(str(i) + ":")}
        for j, tag in enumerate(tags[:, i].tolist()):
            if tag in vocab:
                test[j, offset + vocab[tag] - lo] = 1.0
        offset += hi - lo
    assert offset == test.shape[1]
    pred = forward(test, model.net)
    assert np.isfinite(pred).all()
    pos = 0
    err = 0.0
    for room in v["regions"]:
        if room["room"] not in r["zones"]:
            continue
        model = type(model)(model.net, model.meta)
        last = None
        for step, raw, d, e in read_zone(f, room):
            t = step - 1
            p = observed(hide(raw))
            if last is not None and isinstance(model, TimeModel):
                model.observe(last, p, t)
            last = p
            if d["t"] != t or d["task"] != "fight" or p["blocked"]:
                continue
            people = model.predict(p, t)
            if t + 24 > room["end"]:
                continue
            for q, y, known in people:
                assert times[pos] == t and ids[pos] == q["uid"]
                err = max(err, float(np.abs(y.ravel() - pred[pos]).max()))
                pos += 1
    assert pos == len(pred) and pos > 0 and err < 0.00002
    return dict(batch=r["batch"], id=r["id"], samples=pos, max_error=err)


def release(name):
    tree = LOG / "sweep"
    protocol = tree / ("selection02.json" if name == "space02" else "selection01.json")
    p = read(protocol)
    if p.get("memory"):
        verify(p["memory"])
    assert (
        p["applies"] == name
        and p["fit"] == sha(BASE / "sweep_fit.py")
        and p["guard"] == sha(BASE / "sweep_guard.py")
    )
    root = tree / p.get("dataset", "sweep01")
    assert sha(root / "index.json") == p["data"]
    path = tree / name
    f = read(path / "frozen.json")
    best = path / f["best"]["weight"]
    assert sha(best) == f["best"]["sha"]
    stats = f["validation"]
    bins = stats["intervals"]
    avg = float(np.mean([q["average_precision"] or 0 for q in bins]))
    valid = avg >= p["min_mean_ap"] and all(
        q["positive"] >= p["min_positive"]
        and q["precision"] >= p["min_precision"]
        and q["recall"] >= p["min_recall"]
        for q in bins[:2]
    )
    valid = (
        valid
        and stats["contrasts"] > 0
        and stats["predicted_overlap"] <= stats["all_options"] * p["max_overlap_fraction"]
    )
    with np.load(best, allow_pickle=False) as weights:
        model = (TimeModel if p.get("memory") else SweepModel)(dict(weights), f)
    row = max(
        (v for v in read(root / "index.json") if v["fold"] == 1 and v["n"] > 0),
        key=lambda q: q.get("memory_rows", 0),
    )
    parity = validate(model, root / row["file"], row)
    result = dict(
        name=name,
        act=bool(valid),
        development=stats,
        mean_ap=avg,
        parity=parity,
        weights=sha(best),
        preset=sha(protocol),
    )
    seal(path / "decision.json", result)
    dest = CONF / (name + ".npz")
    assert not dest.exists() and not dest.with_suffix(".json").exists()
    shutil.copyfile(best, dest)
    assert sha(dest) == sha(best)
    seal(dest.with_suffix(".json"), f)
    print(typed(result), flush=True)


if __name__ == "__main__":
    release(sys.argv[1])
