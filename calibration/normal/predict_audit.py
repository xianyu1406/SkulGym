"""Independent NumPy verification of the deployed CPU model against the held
calibration samples. Summaries based on new encounters are separate outputs.
"""

from basech import *
from forecast import Predictor, forward, HEADS
from forecast_guard import load_net
from cast_data import collect
import numpy as np


def metric(prob, target, h):
    y = np.asarray(target, dtype=bool)
    pos = np.asarray(prob) >= h
    good = int(np.sum(y & pos))
    a = int(np.sum(pos))
    n = int(np.sum(y))
    return dict(
        rows=len(y),
        positive=n,
        alarms=a,
        tp=good,
        p=good / max(1, a),
        r=good / max(1, n),
        f=2 * good / max(1, n + a),
    )


def verify(net, cfg, fn):
    y = cfg["vocab"]
    ranges = cfg["ranges"]
    columns = sum(hi - lo for lo, hi in ranges)
    assert max(y.values()) == len(y) == columns
    with np.load(fn, allow_pickle=False) as data:
        d = np.zeros((len(data["x"]), cfg["dim"]), np.float32)
        d[:, :48] = data["x"]
        tags = data["categories"]
        fresh = np.zeros(len(d), dtype=bool)
        for k in range(3):
            ids = np.array([y.get(str(k) + ":" + v, 0) for v in tags[:, k].tolist()])
            if k == 2:
                fresh = ids == 0
            yes = ids > 0
            d[np.arange(len(d))[yes], 47 + ids[yes]] = 1.0
        return forward(d, net), data["delay"], fresh


def recheck(tag):
    net, info = load_net(tag)
    origin = LOG / "cast" / info["version"]
    dataset = LOG / "cast" / read(origin / "plan.json")["input"]
    check = read(origin / "results.json")
    p = []
    target = []
    groups = set()
    calls = 0
    model = Predictor(net, info)
    for entry in read(dataset / "summary.json"):
        if entry["fold"] != 0:
            continue
        path = dataset / entry["file"]
        assert sha(path) == entry["hash"]
        groups.add(entry["seed"])
        scores, tags, _ = verify(net, info, path)
        with np.load(path, allow_pickle=False) as z:
            samples = z["x"]
            labels = z["categories"]
        for i in range(0, len(scores), 181):
            inp = [
                (j, samples[j].tolist(), labels[j].tolist())
                for j in range(i, min(i + 5, len(scores)))
            ]
            model.encoder.rows = inp
            model.encoder.stamp = i
            predicted = model.predict({}, i, [])
            assert np.allclose(
                scores[i : i + len(inp)], np.asarray([q[1] for q in predicted]), atol=2e-6
            )
            calls += 1
        p.append(scores)
        target.append(tags)
    p = np.concatenate(p)
    target = np.concatenate(target)
    with np.load(origin / "hold.npz", allow_pickle=False) as z:
        assert np.array_equal(target[:, None] <= np.asarray(HEADS), z["target"].astype(bool))
        diff = np.max(np.abs(p - z["p"]))
        assert diff < 3e-6
    result = []
    for k, h in enumerate(HEADS):
        m = metric(p[:, k], target <= h, info["thresholds"][k])
        expected = check["hold"][k]["trained"]
        assert [m["tp"], m["alarms"], m["positive"]] == [
            expected["tp"],
            expected["alerts"],
            expected["positive"],
        ]
        result.append(m)
    return dict(
        seeds=len(groups),
        rows=len(p),
        batch_checks=calls,
        thresholds=info["thresholds"],
        maxdiff=float(diff),
        metrics=result,
        source=sha(Path(__file__)),
    )


def post(tag, n, i):
    net, meta = load_net(tag)
    v = runs(n, False)[i]
    assert v["status"] not in ("technical", "active")
    fp = batch(n) / v["file"]
    assert sha(fp) == v["sha256"]
    out = LOG / "cast" / "validation" / tag / n
    out.mkdir(parents=True, exist_ok=True)
    f = out / (str(i) + ".npz")
    if not f.exists():
        data, details = collect(fp, v)
        seal(out / (str(i) + "-summary.json"), details | dict(source=sha(fp)))
        np.savez_compressed(f, **data)
    new, pobs, novel = verify(net, meta, f)
    with np.load(f, allow_pickle=False) as u:
        rooms = u["room"]
    report = []
    for chapter in sorted(set(a["chapter"] for a in v["regions"])):
        for kind in ("combat", "mid"):
            scope = [
                a["room"] for a in v["regions"] if a["kind"] == kind and a["chapter"] == chapter
            ]
            if not scope:
                continue
            mask = np.isin(rooms, scope)
            for novelty, z in [("all", mask), ("new", mask & novel)]:
                if not np.any(z):
                    continue
                item = metric(new[z, 1], pobs[z] <= 10, meta["thresholds"][1])
                report.append(
                    dict(batch=n, trial=i, chapter=chapter, scope=kind, group=novelty, **item)
                )
    return report


if __name__ == "__main__":
    tag = sys.argv[1]
    if len(sys.argv) == 2:
        result = recheck(tag)
        seal(LOG / "cast" / (tag + "-parity.json"), result)
        print(typed(result))
    else:
        for i in sys.argv[3:]:
            n = sys.argv[2]
            rows = post(tag, n, int(i))
            seal(LOG / "cast" / "validation" / tag / n / (i + "-scores.json"), rows)
            for r in rows:
                print(typed(r), flush=True)
