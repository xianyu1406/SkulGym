"""Versioned opening families. No policy rollouts in allocation."""

import random
import numpy as np
from shared5 import CFG, C41, V41, OUT, read, write, keyhash, csvout
from partition import prior, describe, point
from batch5 import prepare, L
import torch


def reference():
    a, b = prior()
    old = a + b
    prior_cases = (
        sum((read(C41 / (name + ".json")) for name in ("train", "validation", "blind")), [])
        + read(V41 / "extra-lock.json")["initial"]
    )
    old_keys = {keyhash(q["keys"]) for q in old + prior_cases}
    states = [point(z) for z in describe(old)] + [point(q["state"]) for q in prior_cases]
    return old_keys, np.array(states)


def legacy():
    rows = []
    for q in read(V41 / "extra-lock.json")["initial"] + [
        c for c in read(C41 / "blind.json") if c["name"] in ("b017-cold-late", "b004-ready")
    ]:
        for lead in (0, 16):
            keys = q["keys"][: len(q["keys"]) - lead]
            rows.append(
                dict(
                    name=q["name"],
                    seed=q["seed"],
                    lead=lead,
                    keys=keys,
                    hash=keyhash(keys),
                    group="regression",
                    split="legacy",
                )
            )
    return rows


def generate():
    rng = random.Random(663952)
    used, old = reference()
    used.update(q["hash"] for q in legacy())
    samples = []

    def add(kind, v):
        h = keyhash(v)
        if h in used:
            return
        used.add(h)
        samples.append(dict(kind=kind, keys=v, hash=h))

    for n in range(13, 63):
        for delay in (0, 4, 9, 14, 21, 30):
            for h in (1, 2):
                for count in (3, 9, 15, 22):
                    add(
                        "strike",
                        [2] * n + [0] * (n % 3 + 1) + [9] + [0] * (35 + delay) + [h] * count,
                    )
        for delay in (0, 4, 9, 16, 23, 31):
            for gap in (5, 11, 17, 24):
                h = 1 if gap % 2 else 2
                add("reverse", [2] * n + [1] * gap + [0] * delay + [2] * (n % 6 + 1) + [0] * 5)
                add(
                    "chain",
                    [2] * n
                    + [9]
                    + [0] * 20
                    + [h] * 3
                    + [9 + h]
                    + [0] * (20 + delay)
                    + [1] * (gap // 2),
                )
        for dt in (2, 6, 10, 14, 18, 22, 26, 30, 34, 39):
            for gap in (6, 14, 20):
                for side in (1, 2):
                    add(
                        "charged",
                        [2] * n + [0] * 3 + [6] + [0] * (gap - 1) + [6 + side] + [0] * (22 + dt),
                    )
                    add(
                        "retreat",
                        [2] * n + [9] + [0] * (gap + 10) + [6 + side] + [0] * 24 + [side] * dt,
                    )
                    add(
                        "cool",
                        [2] * n
                        + [0] * (gap // 3)
                        + [6]
                        + [0] * (23 + dt // 2)
                        + [side] * (dt - dt // 2),
                    )
    rng.shuffle(samples)
    # Canonical reference for binning is independent of the random test streams.
    z = describe(samples)
    eligible = []
    for q, s in zip(samples, z, strict=True):
        if s["player"] != 100 or min(s["hp"]) < 14 or not -1300 <= s["x"] <= 7180 or s["dash"]:
            continue
        if s["mode"] != 0:
            continue
        eta = sorted(46 - a for a in s["wind"] if a)
        gap = abs(s["pos"][0] - s["pos"][1])
        if eta and min(eta) < 5:
            continue
        if s["cd"] >= 17 and eta and eta[0] <= 18:
            g = "late"
        elif s["cd"] > 0:
            g = "cold"
        elif len(eta) == 2 and eta[1] - eta[0] <= 9:
            g = "overlap"
        elif eta and eta[0] <= 16:
            g = "warning"
        elif gap >= 2800:
            g = "split"
        elif gap <= 940:
            g = "cluster"
        else:
            g = "turn"
        eligible.append(q | dict(state=s, group=g, gap=gap, eta=eta))
    groups = ("split", "cluster", "turn", "overlap", "warning", "cold", "late")
    print(
        "pool",
        len(samples),
        len(eligible),
        [(k, sum(q["group"] == k for q in eligible)) for k in groups],
    )
    chosen = []

    def assign(label, count, seeds):
        selected = []
        for k in groups:
            group = [q for q in eligible if q["group"] == k]
            for j in range(count):

                def cost(q, k=k, j=j):
                    s = q["state"]
                    goal = 1 if j % 2 == 0 else -1
                    dist = abs(s["x"] - (3200 if j % 2 else 4930))
                    if k == "late":
                        dist = (
                            abs(s["cd"] - (23 if j % 2 else 32)) * 120
                            + abs(q["eta"][0] - (14 if j % 2 else 9)) * 230
                        )
                    if k == "split":
                        dist -= q["gap"] * 0.6
                    if k == "overlap":
                        dist += abs(q["eta"][0] - q["eta"][1]) * 160
                    return (
                        dist / 1200
                        + (s["face"] != goal) * 3
                        + (0.5 if q["kind"] == "charged" else 0)
                        + (0.4 if s["x"] >= 6200 else 0)
                    )

                for q in sorted(group, key=cost):
                    v = np.array(point(q["state"]))
                    if any(np.max(np.abs(np.array(point(c["state"])) - v)) < 1 for c in chosen):
                        continue
                    if np.any((np.abs(old - v) < 1).all(1)):
                        continue
                    selected.append(q)
                    chosen.append(q)
                    break
                else:
                    raise RuntimeError((label, k, j))
        for j, q in enumerate(selected):
            q.update(
                name=f"{label}-{j:02d}-{q['group']}",
                seed=seeds[j % len(seeds)],
                split=label,
                lead=0,
            )
        return selected

    base = assign("first", 2, [476, 462, 120, 209, 298, 551, 565])
    final = assign("final", 2, [45, 59, 134, 148, 223, 237, 312])
    val = assign("val", 4, [490])
    block = np.array([point(q["state"]) for q in chosen])
    train = [q for q in eligible if not np.any((np.abs(block - point(q["state"])) < 1).all(1))]
    for j, q in enumerate(train):
        q.update(name=f"learn-{j}", seed=13791, split="train", lead=0)
    # Approach before either enemy has woken. Retain unique reverse-facing
    # starts beyond every prior reference and the current learning pool.
    cache = np.vstack((old, block, [point(q["state"]) for q in train]))
    extra = [dict(keys=[2] * n + [1] * m + [0] * 3) for n in range(5, 39) for m in (4, 9, 14, 23)]
    entries = []
    for q, z in zip(extra, describe(extra), strict=True):
        h = keyhash(q["keys"])
        x = point(z)
        if h in used or z["x"] < -1300 or np.any((abs(cache - x) < 1).all(1)):
            continue
        entries.append(
            q | dict(hash=h, state=z, kind="approach", lead=0, group="approach", eta=[], gap=3250)
        )
        cache = np.vstack((cache, x))
        used.add(h)
    for i, entry in enumerate(entries[:4]):
        label = "first" if i % 2 == 0 else "final"
        subset = base if label == "first" else final
        subset.append(
            entry
            | dict(
                name=f"{label}-{len(subset):02d}-approach", seed=(298, 45, 490, 134)[i], split=label
            )
        )
    for k, d in (
        ("first", base),
        ("final", final),
        ("train", train),
        ("val", val),
        ("legacy", legacy()),
    ):
        print(k, len(d), flush=True)
        write(CFG / f"{k}.json", d)


def check():
    used, p = reference()
    out = []
    for group in ("train", "first", "final", "val"):
        data = read(CFG / f"{group}.json")
        assert len(data) >= 12
        points = []
        for q in data:
            h = keyhash(q["keys"])
            assert h == q["hash"] and h not in used
            used.add(h)
            x = point(q["state"])
            if group != "train":
                assert not np.any((abs(p - x) < 1).all(1))
            points.append(x)
            out.append(
                dict(
                    split=group,
                    name=q["name"],
                    group=q["group"],
                    seed=q["seed"],
                    hash=h,
                    **q["state"],
                )
            )
        p = np.vstack((p, np.array(points)))
    return out


if __name__ == "__main__":
    generate()
    csvout(OUT / "results/split.csv", check())
