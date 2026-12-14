"""Paired ablation. Change only causal memory, never the sweep targets."""

from basech import *
from control_replay import hide
from control55 import observed
from temporal_hazard import Traces, SIZE
import numpy as np
from collections import Counter


def augment(n, i, ts, uids, facing):
    trial = runs(n)[i]
    path = batch(n) / trial["file"]
    assert sha(path) == trial["sha256"]
    starts = {q["start"] + 1: q["end"] for q in trial["regions"] if q["kind"] == "mid"}
    values = np.zeros((len(ts), SIZE), dtype=np.float32)
    t = 0
    j = 0
    limit = -1
    with gzip.open(path, "rb") as file:
        for line in file:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            t += 1
            if t in starts:
                net = Traces()
                prev = None
                limit = starts[t]
            if t > limit:
                continue
            s = observed(hide(json.loads(line)["state"]))
            if prev is not None:
                net.push(prev, s, t)
            prev = s
            while j < len(ts) and ts[j] == t:
                values[j] = net.features(s, t, int(uids[j]), float(facing[j]))
                j += 1
    assert len(values) == j
    return values.clip(-3.0, 3.0)


def create(name, from_name):
    root = LOG / "sweep" / name
    raw = LOG / "sweep" / from_name
    spec = read(raw / "index.json")
    source = read(raw / "plan.json")
    verify(source["sources"])
    root.mkdir(exist_ok=True, parents=True)
    path = root / "plan.json"
    if not path.exists():
        seal(
            path,
            dict(
                roles=source["roles"],
                allocation=source["allocation"],
                original=from_name,
                protocol="Same training, development and historical retention folds as the baseline. Add 12 current and past floor-field features. No intervention outcomes are training inputs; no group reassignment or new hyperparameter search.",
                sources=manifest(
                    [
                        raw / "index.json",
                        BASE / "field_samples.py",
                        BASE / "temporal_hazard.py",
                        BASE / "ground_chant.py",
                        BASE / "sweep_fit.py",
                    ]
                ),
            ),
        )
    verify(read(path)["sources"])
    out = []
    for q in spec:
        origin = raw / q["file"]
        target = root / q["file"]
        if not q["n"]:
            out.append(q)
            continue
        done = target.with_suffix(".json")
        if not done.exists():
            assert sha(origin) == q["sha"] and not target.exists()
            with np.load(origin, allow_pickle=False) as z:
                data = dict(z)
            m = augment(q["batch"], q["id"], data["time"], data["actor"], data["facing"])
            data["x"] = np.concatenate([data["x"], m], axis=1)
            np.savez_compressed(target, **data)
            with (
                np.load(target, allow_pickle=False) as post,
                np.load(origin, allow_pickle=False) as pre,
            ):
                for k in pre.files:
                    assert np.array_equal(pre[k], post[k][:, :-SIZE] if k == "x" else post[k])
            row = q | dict(sha=sha(target), parent=q["sha"], memory_rows=int(m[:, 0].sum()))
            seal(done, row)
            print(q["file"], row["memory_rows"], flush=True)
        item = read(done)
        assert sha(target) == item["sha"] and item["parent"] == q["sha"]
        out.append(item)
    seal(root / "index.json", out)
    print(len(out), sum(a.get("memory_rows", 0) for a in out), flush=True)


if __name__ == "__main__":
    create(*sys.argv[1:3])
