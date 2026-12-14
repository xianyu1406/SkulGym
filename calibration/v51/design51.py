"""Partition by full input and neighborhood in physical space, before any policy is evaluated."""

import random
from collections import Counter
import numpy as np
import torch
from common51 import ROOT, CFG, OLD, OUT, read, write, keyhash, csvout
from batch5 import prepare, legal, L
from design5 import reference, point

GROUPS = (
    "pinch",
    "wounded",
    "offset",
    "cooldown",
    "turn",
    "critical",
    "cluster",
    "wide",
    "late",
    "crossfire",
)
SCREEN = (91232, 91233, 91234, 91235, 91236, 91237)
TEST = (654, 743, 640, 729, 907, 996)


def old():
    used, points = reference()
    for label in ["train", "val", "first", "final", "legacy"]:
        q = read(ROOT / f"configs/v5/{label}.json")
        used.update(c["hash"] for c in q)
        if label != "legacy":
            points = np.vstack([points, [point(c["state"]) for c in q]])
    return used, points


def population(n=47000):
    rng = random.Random(508011)
    known, _ = old()
    result = []
    for i in range(n):
        m = rng.randint(17, 64)
        keys = [2] * m + [0] * rng.randint(1, 7)
        kind = i % 7
        d = rng.choice([1, 2])
        if kind in (0, 1, 2, 6):
            hits = rng.choice((1, 2, 2, 3, 3, 4, 4, 5))
            for j in range(hits):
                h = rng.choice((0, 0, 0, 1, 2))
                count = rng.randint(1, 6)
                keys += (
                    [9 + h] + [h] * (count - 1) + [0] * (rng.choice([12, 16, 18, 20, 24]) - count)
                )
            if kind == 1:
                keys += [6 + d] + [0] * rng.randint(22, 49)
            elif kind == 2:
                keys += [d] * rng.randint(7, 28) + [0] * rng.randint(1, 28)
            elif kind == 6:
                keys += [0] * rng.randint(3, 35) + [d] * rng.randint(4, 26)
            else:
                keys += [0] * rng.randint(0, 52)
        elif kind == 3:
            keys += [1] * rng.randint(4, 25) + [0] * rng.randint(3, 30) + [2] * rng.randint(1, 17)
        elif kind == 4:
            keys += [6] + [0] * rng.randint(6, 21) + [6 + d] + [0] * rng.randint(23, 54)
        else:
            keys += (
                [9]
                + [0] * rng.randint(14, 33)
                + [6 + d]
                + [0] * rng.randint(23, 42)
                + [d] * rng.randint(1, 15)
            )
        keys += [0] * rng.randint(2, 7)
        h = keyhash(keys)
        if h in known:
            continue
        known.add(h)
        result.append(dict(keys=keys, hash=h))
    rng.shuffle(result)
    return result


def base_state(s, a):
    return dict(
        x=int(s[L.X]) - 5000,
        face=int(s[L.FACE]),
        cd=int(s[L.DCD]),
        combo=int(a[9]),
        mode=int(s[L.MODE]),
        phase=int(s[L.AGE]) if s[L.MODE] else 0,
        wind=[int(a[j]) if 0 < a[j] <= 45 else 0 for j in (2, 12)],
        pos=[int(s[L.BX]) - 5000, int(s[L.X2]) - 5000],
        hp=[int(s[L.BHP]), int(s[L.HP2])],
        dir=[int(a[4]), int(a[14])],
        player=int(s[L.HP]),
        dash=int(s[L.DASH]),
    )


def groups(z):
    dx = [x - z["x"] for x in z["pos"]]
    near = int(abs(dx[0]) > abs(dx[1]))
    hp = z["hp"]
    gap = abs(dx[0] - dx[1])
    wind = z["wind"]
    fr = wind[1 - near]
    opposite = dx[0] * dx[1] < 0
    threats = [
        0 < a <= 45 and -0.60 <= (-b / 1000 - 0.067) * f <= 1.70
        for a, b, f in zip(wind, dx, z["dir"], strict=True)
    ]
    if z["cd"] >= 10 and max(wind) >= 26:
        return "cooldown"
    if hp[near] <= 16 and fr >= 12:
        return "wounded"
    if min(hp) <= 10 and max(wind) > 0:
        return "critical"
    if all(threats) and abs(wind[0] - wind[1]) >= 4:
        return "crossfire"
    if min(wind) > 0 and abs(wind[0] - wind[1]) >= 8:
        return "offset"
    if max(wind) >= 34 and any(threats):
        return "late"
    if opposite and min(map(abs, dx)) >= 300:
        return "pinch"
    if dx[near] * z["face"] < 0 and abs(dx[near]) >= 550:
        return "turn"
    if gap <= 1250 and max(map(abs, dx)) < 1870:
        return "cluster"
    if gap >= 2400:
        return "wide"
    return "mix"


def screen(cases, device, seeds=SCREEN):
    n = len(cases)
    valid = torch.ones(n, dtype=torch.bool, device=device)
    for k, seed in enumerate(seeds):
        # Independent reachable rolls, including a one-tick shift of the takeover.
        delta = (0, 0, 1, -1, 2, 0)[k]
        tasks = [
            q | dict(keys=q["keys"] + [0] * delta if delta >= 0 else q["keys"][:delta])
            for q in cases
        ]
        b = prepare(tasks, device, seed)
        valid &= legal(b) & (b[0][:, L.BHP] >= 4) & (b[0][:, L.HP2] >= 4) & (b[0][:, L.X] < 12200)
    return valid.cpu().numpy()


def build():
    pool = population()
    s, w, _ = prepare(pool, "cuda", 510911, speeds=torch.tensor([[53, 57]] * len(pool)))
    initial = []
    for q, v, u in zip(pool, s.cpu().numpy(), w.cpu().numpy(), strict=True):
        z = base_state(v, u)
        if z["player"] != 100 or min(z["hp"]) < 5 or z["dash"] or not -1150 < z["x"] < 7050:
            continue
        if z["mode"] and z["phase"] < 9:
            continue
        initial.append(q | dict(group=groups(z), state=z))
    stable = screen(initial, "cuda")
    data = [q for q, k in zip(initial, stable, strict=True) if k]
    counts = Counter(q["group"] for q in data)
    print(
        "programs",
        len(pool),
        "nominal valid",
        len(initial),
        "screen",
        len(data),
        counts,
        flush=True,
    )
    _, ref = old()
    chosen = []

    def assign(label, count):
        part = []
        for g in GROUPS:
            source = [q for q in data if q["group"] == g]
            for k in range(count):

                def rank(q, k=k, g=g):
                    z = q["state"]
                    dx = [x - z["x"] for x in z["pos"]]
                    hp = z["hp"]
                    near = int(abs(dx[0]) > abs(dx[1]))
                    score = abs(z["x"] - (2900 if k % 2 else 5300)) / 2700
                    if g == "critical":
                        score += min(hp) * 0.13 + abs(max(z["wind"]) - 21) * 0.03
                    if g == "wounded":
                        score += hp[near] * 0.07 + abs(z["wind"][1 - near] - 26) * 0.08
                    if g == "cooldown":
                        score += (
                            abs(z["cd"] - (24 if k % 2 else 15)) * 0.07
                            + abs(max(z["wind"]) - (36 if k % 2 else 28)) * 0.09
                        )
                    if g in ("late", "crossfire"):
                        score += abs(max(z["wind"]) - (34 if k % 2 else 40)) * 0.09
                    if g == "offset":
                        score += abs(abs(z["wind"][0] - z["wind"][1]) - 17) * 0.1
                    if g == "wide":
                        score += abs(max(map(abs, dx)) - 3200) * 0.001
                    score += (z["face"] != (-1 if k % 2 else 1)) * 0.25
                    return score

                for q in sorted(source, key=rank):
                    x = point(q["state"])
                    if any(np.max(abs(np.asarray(point(c["state"])) - x)) < 1 for c in chosen):
                        continue
                    if (abs(ref - x) < 1).all(1).any():
                        continue
                    chosen.append(q)
                    part.append(q)
                    break
                else:
                    if label == "blind":
                        raise RuntimeError((g, k, len(source)))
                    break
        return part

    blind = assign("blind", 2)
    val = assign("val", 5)
    if len(blind) != 20:
        raise ValueError(len(blind))
    block = np.array([point(q["state"]) for q in chosen])
    train = []
    totals = Counter()
    for c in data:
        if totals[c["group"]] >= 460:
            continue
        x = point(c["state"])
        if (abs(block - x) < 1).all(1).any():
            continue
        # Exclude temporal augmentations that would exactly coincide with a reserved input.
        if any(
            keyhash(c["keys"][: len(c["keys"]) - 1] if d == -1 else c["keys"] + [0] * d)
            in {q["hash"] for q in chosen}
            for d in (-1, 1, 2)
        ):
            continue
        train.append(c)
        totals[c["group"]] += 1
    for name, items in (("train", train), ("val", val), ("blind", blind)):
        for i, c in enumerate(items):
            c.update(
                name=f"{name}-{i:03}-{c['group']}",
                seed=TEST[i % len(TEST)] if name == "blind" else (1085 if name == "val" else 13791),
                split=name,
            )
        write(CFG / f"{name}.json", items)
        print(name, len(items), Counter(c["group"] for c in items), flush=True)
    write(
        CFG / "screen.json",
        dict(
            n=len(pool),
            prequalified=len(initial),
            robust=len(data),
            seeds=SCREEN,
            group_counts=counts,
            conditions="Full player HP, both hp >= 4, no right wall, six development rolls, -1 to +2 tick shift. No policy inference.",
        ),
    )
    csvout(OUT / "results/split.csv", verify_partition())


def verify_partition():
    used, old_points = old()
    result = []
    for label in ("train", "val", "blind"):
        cases = read(CFG / (label + ".json"))
        if label == "blind":
            assert len(cases) == 20
        points = []
        for q in cases:
            h = keyhash(q["keys"])
            assert h == q["hash"] and h not in used
            used.add(h)
            x = point(q["state"])
            if label != "train":
                assert not (abs(old_points - x) < 1).all(1).any()
                assert not any(np.max(abs(np.array(y) - x)) < 1 for y in points)
            points.append(x)
            result.append(
                dict(
                    split=label,
                    group=q["group"],
                    name=q["name"],
                    hash=h,
                    seed=q["seed"],
                    **q["state"],
                )
            )
        old_points = np.vstack([old_points, points])
    return result


if __name__ == "__main__":
    build()
