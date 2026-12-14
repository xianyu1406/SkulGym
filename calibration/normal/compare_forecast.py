"""Measure old and new networks on identical examples, using CPU inference.
The locked deployment check only reads the development scores. Earlier
holdouts are reported separately as retrospective diagnostics.
"""

from basech import *
from forecast import HEADS, forward
import numpy as np
from time import perf_counter


def metrics(y, s, cut):
    truth = np.asarray(y, bool)
    order = np.argsort(-s, kind="stable")
    ends = np.r_[np.nonzero(np.diff(s[order]))[0], len(s) - 1]
    hits = np.cumsum(truth[order])[ends]
    ap = np.sum(np.diff(np.r_[0, hits]) * hits / (ends + 1)) / max(1, hits[-1])
    n = int((s >= cut).sum())
    m = int(truth.sum())
    k = int(np.logical_and(s >= cut, truth).sum())
    return dict(
        precision=k / max(1, n),
        recall=k / max(1, m),
        average_precision=float(ap),
        brier=float(np.mean((s - truth) ** 2)),
        n=len(y),
        positives=m,
        calls=n,
        tp=k,
    )


def measure(where, data, roles, cfg, w):
    trials = []
    elapsed = 0.0
    total = 0
    for item in data:
        if not item["rows"] or item["fold"] not in roles:
            continue
        file = where / item["file"]
        assert sha(file) == item["hash"]
        with np.load(file, allow_pickle=False) as f:
            x = f["x"]
            tags = f["categories"]
            delay = f["delay"]
        base = x.shape[1]
        dense = np.zeros((len(x), cfg["dim"]), np.float32)
        dense[:, :base] = x
        for col in range(3):
            ids = np.array(
                [cfg["vocab"].get(str(col) + ":" + v, 0) for v in tags[:, col]], dtype=np.int32
            )
            mask = ids > 0
            dense[np.nonzero(mask)[0], base + ids[mask] - 1] = 1
        t0 = perf_counter()
        score = forward(dense, w)
        elapsed += perf_counter() - t0
        total += len(x)
        trials.append((score, delay))
    values = np.concatenate([q[0] for q in trials])
    true = np.concatenate([q[1] for q in trials])
    assert np.isfinite(values).all()
    out = [metrics(true <= h, values[:, j], cfg["thresholds"][j]) for j, h in enumerate(HEADS)]
    return dict(
        heads=out,
        weighted=sum(v["average_precision"] * w for v, w in zip(out, (0.18, 0.56, 0.26))),
        rows=total,
        cpu_inference_seconds=elapsed,
    )


def main(src, fit, export):
    base = LOG / "cast" / src
    folder = LOG / "cast" / fit
    plan = read(base / "plan.json")
    data = read(base / "summary.json")
    results = {}
    for key, path in [("old", CONF / "cast01.json"), ("update", folder / "frozen.json")]:
        cfg = read(path)
        file = path.with_suffix(".npz") if key == "old" else path.parent / cfg["best"]["weight"]
        assert sha(file) == cfg["best"]["sha"]
        with np.load(file, allow_pickle=False) as w:
            weights = dict(w)
        results[key] = measure(base, data, plan["roles"]["dev"], cfg, weights)
        results[key]["sha"] = sha(file)
        if key == "update":
            assert abs(results[key]["weighted"] - cfg["best"]["val_score"]) < 0.001
    cur = results["update"]
    ref = results["old"]
    gain = cur["weighted"] - ref["weighted"]
    ap10 = cur["heads"][1]["average_precision"] - ref["heads"][1]["average_precision"]
    brier = cur["heads"][1]["brier"] / ref["heads"][1]["brier"]
    chosen = bool(gain > 0 and ap10 > -0.005 and brier <= 1.08)
    seal(
        folder / "comparison.json",
        dict(
            input=sha(base / "summary.json"),
            gate=plan["gate"],
            scores=results,
            improvement=gain,
            ap10=ap10,
            brier_ratio=brier,
            approved_for_live_ablation=chosen,
            code=sha(Path(__file__)),
        ),
    )
    print(
        "dev",
        results["old"]["weighted"],
        results["update"]["weighted"],
        "gain",
        gain,
        "delta10",
        ap10,
        "brier",
        brier,
        "eligible",
        chosen,
        flush=True,
    )
    if chosen:
        assert re.fullmatch(r"cast[0-9]+", export)
        for file, ext in [
            (folder / cfg["best"]["weight"], ".npz"),
            (folder / "frozen.json", ".json"),
        ]:
            dst = CONF / (export + ext)
            with file.open("rb") as a, dst.open("xb") as b:
                shutil.copyfileobj(a, b)
            assert sha(dst) == sha(file)
    # No tuning or choice based on the following comparison.
    details = {}
    for key, path in [("old", CONF / "cast01.json"), ("update", folder / "frozen.json")]:
        cfg = read(path)
        file = path.with_suffix(".npz") if key == "old" else path.parent / cfg["best"]["weight"]
        with np.load(file, allow_pickle=False) as weights:
            details[key] = measure(base, data, plan["roles"]["hold"], cfg, dict(weights))
    seal(folder / "old-hold-comparison.json", details)
    print("retrospective old hold", [(k, v["rows"], v["weighted"]) for k, v in details.items()])


if __name__ == "__main__":
    main(*sys.argv[1:])
