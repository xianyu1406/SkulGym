"""Input and state separation before any policy is scored. No policy loaded."""

import random
from collections import Counter
import numpy as np
from common41 import CFG, OUT, ROOT, OLD, write, read, keyhash, csvout
from skulgym.duel41.core import prepare, L


def prior():
    old = read(OLD / "ppo4/prefixes.json")["programs"]
    p = read(ROOT / "configs/v4/exams.json")
    old += p["validation"] + p["blind"]
    used = {tuple(c["keys"]) for c in old}
    stress = []

    def add(name, keys):
        if tuple(keys) in used:
            return
        used.add(tuple(keys))
        stress.append(dict(name=name, keys=keys))

    for n in range(10, 77, 2):
        for j in (2, 6, 11):
            add(f"walk_{n}_{j}", [2] * n + [0] * j)
    for n in range(46, 77, 2):
        for back in (3, 10, 18):
            for j in (3, 6):
                add(f"turn_{n}_{back}_{j}", [2] * n + [1] * back + [0] * j)
    for n in range(12, 49, 3):
        for j in (1, 8, 16, 26):
            add(f"dash_{n}_{j}", [2] * n + [6] + [0] * (23 + j))
    for n in range(24, 45, 2):
        for j in (54, 62, 68, 72, 74, 76):
            add(f"strike_{n}_{j}", [2] * n + [9] + [0] * j)
    assert len(stress) == 310
    for name in ("probe", "check", "confirm", "controls", "edges", "stride"):
        old += read(ROOT / f"configs/v4/{name}.json")
    old += read(CFG / "fit.json") + read(CFG / "check.json")
    return old, stress


def candidates():
    def push(group, keys):
        if tuple(keys) not in used:
            used.add(tuple(keys))
            data.append(dict(kind=group, keys=keys))

    data = []
    old, stress = prior()
    used = {tuple(x["keys"]) for x in old + stress}
    rng = random.Random(93271)
    for n in range(7, 77):
        for i in (0, 3, 8, 13, 17, 21, 26):
            push("walk", [2] * n + [0] * i)
        if n >= 39:
            for j in (2, 7, 12, 17, 22, 27, 31, 35):
                for t in (0, 5, 10, 15):
                    push("turn", [2] * n + [1] * j + [0] * t)
    for n in range(19, 52):
        for age in (31, 42, 51, 55, 59, 62, 65, 67, 69, 71, 73, 74, 75):
            for back in (0, 3, 7):
                push("strike", [2] * n + [0] * (n % 4) + [9] + [0] * (age - back) + [1] * back)
        for wait in (0, 2, 4, 5, 7, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36, 39):
            for move in (0, 1, 2):
                length = 0 if not move else min(wait, 3 + 2 * (n % 5))
                push("dash", [2] * n + [6] + [0] * 23 + [move] * length + [0] * (wait - length))
        for m in (7, 13, 21):
            for t in (7, 18, 26):
                push("double", [2] * n + [6] + [0] * (m - 1) + [7] + [0] * (23 + t))
    for n in range(19, 45):
        for gap in (2, 5, 9):
            push("fresh", [2] * n + [1] * gap + [2] * 2 + [0] * (n % 3))
    rng.shuffle(data)
    return data


def describe(cases):
    s, w, _ = (t.numpy() for t in prepare(cases, "cpu"))
    out = []
    for q, p, a in zip(cases, s, w, strict=True):
        ages = [int(a[j]) if 0 < a[j] <= 45 else 0 for j in (2, 12)]
        out.append(
            dict(
                x=int(p[L.X]) - 5000,
                face=int(p[L.FACE]),
                cd=int(p[L.DCD]),
                combo=int(a[9]),
                mode=int(p[L.MODE]),
                phase=int(p[L.AGE]) if p[L.MODE] else 0,
                wind=ages,
                pos=[int(p[L.BX]) - 5000, int(p[L.X2]) - 5000],
                hp=[int(p[L.BHP]), int(p[L.HP2])],
                dir=[int(a[4]), int(a[14])],
                player=int(p[L.HP]),
                dash=int(p[L.DASH]),
            )
        )
    return out


def point(z):
    return [
        z["x"] / 175,
        z["face"],
        z["cd"] / 5,
        z["combo"] / 5,
        z["mode"],
        z["phase"] / 4,
        z["dash"] / 4,
        *(t / 225 for t in z["pos"]),
        *(t / 5 for t in z["hp"]),
        *z["dir"],
        *(t / 4 if t else -2 for t in z["wind"]),
    ]


def classify(z):
    gaps = [46 - t for t in z["wind"] if t]
    if z["cd"] > 0:
        if gaps and min(gaps) <= 16:
            return "cold-late"
        return "cold"
    if len(gaps) == 2 and abs(gaps[0] - gaps[1]) <= 14:
        return "double"
    if gaps and min(gaps) <= 12:
        return "ready"
    if gaps:
        return "early"
    if z["x"] > 3500 or z["face"] < 0:
        return "turn"
    return "free"


def separate():
    old, stress = prior()
    hist = describe(old + stress)
    occupied = np.array([point(z) for z in hist])
    cases = candidates()
    eligible = []
    for q, z in zip(cases, describe(cases), strict=True):
        if z["player"] != 100 or min(z["hp"]) <= 0 or z["x"] >= 7660:
            continue
        kind = classify(z)
        eligible.append(q | dict(hash=keyhash(q["keys"]), state=z, group=kind))
    print("eligible", len(eligible), Counter(q["group"] for q in eligible))
    points = np.array([point(q["state"]) for q in eligible])
    blocked = np.zeros(len(points), dtype=bool)
    splits = {}

    def close(p):
        return (np.abs(points - p) < 1).all(axis=1)

    for p in occupied:
        blocked |= close(p)
    # Round robin coverage. Candidate ranking uses initial geometry only.
    for split, quotas in (
        ("blind", dict(free=2, turn=2, ready=3, early=2, double=2, cold=3, **{"cold-late": 4})),
        (
            "validation",
            dict(free=5, turn=6, ready=7, early=5, double=6, cold=7, **{"cold-late": 8}),
        ),
    ):
        chosen = []
        for group, count in quotas.items():
            for j in range(count):
                ids = [i for i, q in enumerate(eligible) if not blocked[i] and q["group"] == group]
                if not ids:
                    break

                def rank(i):
                    q = eligible[i]
                    z = q["state"]
                    preferred = {
                        "free": "fresh",
                        "turn": "turn",
                        "ready": "strike",
                        "early": "strike",
                        "double": "turn",
                        "cold": "double",
                        "cold-late": "dash",
                    }[group]
                    if j % 2:
                        preferred = (
                            "turn"
                            if group in ("double", "ready", "early")
                            else "dash"
                            if "cold" in group
                            else "walk"
                        )
                    dt = min([46 - v for v in z["wind"] if v] or [46])
                    aim = [3, 7, 11, 15][j % 4] if group in ("ready", "cold-late") else 24
                    target = [1780, 3050, 3900, 4460, 5660][j % 5]
                    if group == "free":
                        target = 900 if j % 2 == 0 else 2500
                    return (
                        2 * (q["kind"] != preferred)
                        + abs(dt - aim) / 4
                        + abs(z["x"] - target) / 2500
                        + 4 * (z["mode"] != 0)
                        + int(z["dash"] > 0)
                    )

                i = min(ids, key=rank)
                chosen.append(eligible[i])
                blocked |= close(points[i])
        splits[split] = chosen
    locks = np.array([point(q["state"]) for v in splits.values() for q in v])
    ok = np.ones(len(points), dtype=bool)
    for p in locks:
        ok &= ~close(p)
    splits["train"] = [q for q, v in zip(eligible, ok, strict=True) if v]
    for split, subset in splits.items():
        for j, q in enumerate(subset):
            q.update(
                name=f"{split[0]}{j:03d}-{q['group']}",
                scene="combat",
                seed={
                    "train": 13791,
                    "validation": 490,
                    "blind": (476, 462, 120, 209, 298, 551)[j % 6],
                }[split],
            )
        print(split, len(subset), Counter(q["group"] for q in subset))
        write(CFG / (split + ".json"), subset)
    write(CFG / "stress.json", stress)
    return splits


def check():
    old, stress = prior()
    bank = {key: read(CFG / (key + ".json")) for key in ("train", "validation", "blind")}
    frozen = {keyhash(q["keys"]) for q in old + stress}
    tab = []
    for split, data in bank.items():
        for q in data:
            assert q["hash"] == keyhash(q["keys"]) and q["hash"] not in frozen
            frozen.add(q["hash"])
            tab.append(
                dict(
                    split=split,
                    name=q["name"],
                    key_sha256=q["hash"],
                    scene="05(Clone)",
                    **q["state"],
                )
            )
    prior_points = np.array(
        [point(z) for z in describe(old + stress)] + [point(q["state"]) for q in bank["train"]]
    )
    chosen = bank["blind"] + bank["validation"]
    for q in chosen:
        p = point(q["state"])
        assert not np.any((abs(prior_points - p) < 1).all(axis=1))
        prior_points = np.vstack([prior_points, p])
    return tab


if __name__ == "__main__":
    print(separate()["blind"][0])
    csvout(OUT / "results/split.csv", check())
