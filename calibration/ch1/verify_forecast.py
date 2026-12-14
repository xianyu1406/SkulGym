"""Independently reconstruct disjoint cohorts and validate stored CPU probabilities.
No CUDA, training, or input generation. This model was retained as a negative result.
"""

from basech import *
from contact_features import row, predict
from inspectch import sample


def confirm(tag="telegraph1", variant="risk01"):
    home = LOG / "contact" / tag
    root = home / variant
    plan = read(home / "split.json")
    run = read(root / "config.json")
    assert sha(BASE / "contact_train.py") == run["source"]
    verify(plan["files"])
    assert sha(home / "corpus.json") == run["corpus"]
    allseed = []
    owners = [runs(n) for n in plan["names"]]
    sources = dict(zip(plan["names"], owners, strict=True))
    for n, i in plan["ids"]:
        assert read(lockfile(n))["kind"] != "chapter-eval"
        allseed.append(sources[n][i]["seed"])
    selected = read(root / "selected.json")
    opt = []
    for j in run["rng"]:
        best = read(root / str(j) / "best.json")
        assert best["hash"] == sha(root / str(j) / "chosen.npz")
        record = csvread(root / str(j) / "learning.csv")
        assert len(record) == run["epochs"]
        leader = max(record, key=lambda p: float(p["score"]))
        assert int(leader["epoch"]) == best["epoch"]
        assert abs(float(leader["score"]) - best["score"]) < 1.0e-8
        opt.append(best)
    assert selected == max(opt, key=lambda p: p["score"])
    model = dict(np.load(root / str(selected["seed"]) / "chosen.npz"))
    expected = read(root / "results.json")
    pred = np.load(root / "test.npz")
    id_set = [set() for _ in range(3)]
    folds = [set() for _ in range(3)]
    count = Counter()
    selected_seeds = {}
    tail = 0
    first = []
    maxerr = 0
    for key, dig in sorted(read(home / "corpus.json").items()):
        p = home / key
        assert sha(p) == dig
        with np.load(p) as archive:
            x = archive["x"]
            y = archive["y"]
            ids = archive["ids"]
            groups = archive["info"]
        check = []
        for j, (idx, fold) in enumerate(zip(ids, groups[:, 0], strict=True)):
            keyseed = allseed[idx]
            bucket = 0 if fold < 7 else 1 if fold == 7 else 2
            if selected_seeds.setdefault(keyseed, bucket) != bucket:
                count["quarantined"] += 1
                continue
            id_set[bucket].add(keyseed)
            folds[bucket].add(int(fold))
            count[("fit", "validation", "held")[bucket]] += 1
            if bucket == 2:
                check.append(j)
        if not check:
            continue
        raw = x[check].astype(np.float32)
        for k in (0, 2, 4):
            raw = raw @ model[f"{k}.weight"].T + model[f"{k}.bias"]
            if k < 4:
                raw = np.tanh(raw)
        raw = 1 / (1 + np.exp(np.clip(model["shift"] - raw, -30, 30)))
        end = tail + len(check)
        assert np.array_equal(pred["ids"][tail:end], ids[check])
        assert np.array_equal(pred["actual"][tail:end], y[check])
        assert np.array_equal(pred["meta"][tail:end], groups[check])
        error = np.max(np.abs(raw - pred["value"][tail:end]))
        maxerr = max(maxerr, float(error))
        if len(first) < 3:
            i = check[0]
            tag0, j = plan["ids"][ids[i]]
            first.append((tag0, j, int(groups[i, 1]), x[i], raw[0]))
        tail = end
    assert tail == len(pred["ids"]) and maxerr < 2.0e-5
    assert all(expected[k] == v for k, v in count.items())
    for pool in [id_set, folds]:
        assert len(set.union(*pool)) == sum(len(x) for x in pool)
    for n, i, t, x, prob in first:
        for tick, s, d, e in sample(n, i, None):
            if tick == t:
                assert np.array_equal(np.array(row(s), np.float32), x)
                assert np.allclose(predict(s, model), prob, atol=2.0e-5, rtol=0)
                break
        else:
            raise ValueError((n, i, t))
    for v in expected["performance"]:
        rows = {
            "all": np.ones(tail, dtype=bool),
            "dash_available": pred["meta"][:, 5] > 0,
            "cast": pred["meta"][:, 6] > 0,
        }[v["group"]]
        key = v["head"]
        truth = pred["actual"][rows, key]
        fired = (
            pred["value"][rows, key] >= selected["metrics"][key]["threshold"]
            if v["method"] == "MLP"
            else pred["meta"][rows, 3] > 0
        )
        true_positive = np.count_nonzero(fired & truth)
        assert v["positive"] == int(truth.sum()) and v["n"] == len(truth)
        assert v["alarms"] == int(fired.sum()) and v["tp"] == true_positive
        assert abs(v["f1"] - 2 * true_positive / (v["positive"] + v["alarms"])) < 1e-9
    return dict(
        cohorts=dict(count),
        unique_seed_counts=list(map(len, id_set)),
        verified=tail,
        tables=len(expected["performance"]),
        max_abs=maxerr,
        spot=len(first),
        frozen=selected["hash"],
    )


if __name__ == "__main__":
    print(typed(confirm(*sys.argv[1:])))
