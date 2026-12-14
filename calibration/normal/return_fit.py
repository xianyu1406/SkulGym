"""Calibrate intrinsic speed curves from previous projectile observations.
No actor trajectories, decisions, rooms, seeds, world origins or end markers
are exported to the policy. This measures motion accuracy, not avoidance.
"""

from basech import *
import math
from statistics import median
from collections import defaultdict


def sample(case, external=False):
    n, i = case.split("/")
    v = runs(n, not external)[int(i)]
    assert v["status"] not in ("active", "technical")
    f = batch(n) / v["file"]
    assert v["sha256"] == sha(f)
    seqs = []
    state = {}
    with gzip.open(f, "rb") as stream:
        for l in stream:
            if b"BigShuriken" not in l or not l.startswith(b'{"kind":"frame"'):
                continue
            row = json.loads(l)
            s = row["state"]
            t = s["frame"]
            for p in s["orbs"]:
                if "BigShuriken" not in p["name"] or p["src"] == s["playerId"]:
                    continue
                kind = p["name"].split("(")[0]
                index = p["id"]
                if index not in state or state[index]["last"] != t - 1:
                    traj = dict(
                        name=kind, case=case, first=t, id=index, raw=v["sha256"], points=[], hits=[]
                    )
                    seqs.append(traj)
                    state[index] = traj
                z = state[index]
                z["last"] = t
                z["points"].append((p["x"], p["y"], p["vx"], p["vy"]))
            for h in row["ledger"]["contacts"]:
                if h["shot"] in state and (h["evaded"] or h["absorbed"] or h["damage"]):
                    state[h["shot"]]["hits"].append(
                        [t, h["damage"], h["absorbed"], int(h["evaded"])]
                    )
    return seqs


def fit(data):
    groups = defaultdict(list)
    for z in data:
        pts = z["points"]
        if len(pts) < 120:
            continue
        x, y, u, v = pts[0]
        if math.hypot(u, v) < 0.08:
            continue
        groups[z["name"]].append(
            [((a - x) * u + (b - y) * v) / (u * u + v * v) for a, b, _, _ in pts]
        )
    params = {}
    for key, sets in groups.items():
        if len(sets) < 2:
            continue
        # Downsample the intrinsic profile to a knot every three input ticks.
        length = min(171, min(map(len, sets)) - 1)
        knots = [round(median([r[k] for r in sets]), 6) for k in range(0, length + 1, 3)]
        speeds = [
            math.hypot(*z["points"][0][2:])
            for z in data
            if z["name"] == key and len(z["points"]) > 119
        ]
        params[key] = dict(spacing=3, initial=round(median(speeds), 7), position=knots)
        print(key, len(sets), params[key]["initial"], knots[:3], knots[-4:], flush=True)
    return params


def displacement(param, age):
    table = param["position"]
    step = param["spacing"]
    k = min(len(table) - 2, int(age // step))
    frac = (age - k * step) / step
    return table[k] + frac * (table[k + 1] - table[k])


def compare(model, seqs):
    result = []
    for k, p in model.items():
        for delay in (4, 12, 24, 40, 60):
            fit = []
            old = []
            for z in seqs:
                if z["name"] != k:
                    continue
                pts = z["points"]
                _, _, u, v = pts[0]
                for j, (a, b, dx, dy) in enumerate(pts[:-delay]):
                    tx, ty = pts[j + delay][:2]
                    mixed = displacement(p, j + delay) - displacement(p, j)
                    fit.append(math.hypot(a + u * mixed - tx, b + v * mixed - ty))
                    old.append(math.hypot(a + dx * delay - tx, b + dy * delay - ty))
            if not fit:
                continue
            row = dict(
                kind=k,
                ticks=delay,
                positions=len(fit),
                old_mean=float(np.mean(old)),
                old_p95=float(np.quantile(old, 0.95)),
                curve_mean=float(np.mean(fit)),
                curve_p95=float(np.quantile(fit, 0.95)),
            )
            result.append(row)
            print(
                k,
                delay,
                len(fit),
                *[round(row[c], 4) for c in ("old_mean", "curve_mean", "curve_p95")],
            )
    return result


if __name__ == "__main__":
    tag = sys.argv[1]
    dest = LOG / "defense" / tag
    dest.mkdir(exist_ok=False, parents=True)
    args = sys.argv[2:]
    pivot = args.index("--check")
    source = args[:pivot]
    exam = args[pivot + 1 :]
    assert not set(source) & set(exam)
    seal(
        dest / "design.json",
        dict(
            code=sha(Path(__file__)),
            train=source,
            check=exam,
            scope="future observed projectile position on disjoint recordings; repeated development seeds; not blind gameplay",
        ),
    )
    data = [z for name in source for z in sample(name)]
    params = fit(data)
    assert params
    seal(dest / "fit.json", params)
    hold = [z for name in exam for z in sample(name, True)]
    results = compare(params, hold)
    csvout(dest / "prediction.csv", results)
    for z in data + hold:
        z["length"] = len(z.pop("points"))
    seal(dest / "receipts.json", dict(train=data, check=hold))
