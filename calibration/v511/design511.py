"""Generate legally reachable states; screens use input conditions and passive follow-through only."""

import random
from collections import Counter
import numpy as np
import torch
from common511 import OUT, V51, CFG, read, write, keyhash, csvout
from stress51 import predecessors
from design51 import base_state, point
from batch5 import prepare, legal, L, Engine

DEV = (951484, 674845, 815232, 715287, 348195, 178245, 548257, 345882)
SEEDS = (654, 743, 640, 729, 907, 996, 1085, 565, 490)
GROUPS = ("tight", "escape", "cross", "late", "handover", "early")


def existing():
    keys, centers = predecessors()
    extra = read(V51 / "pressure-programs.json") + read(V51 / "handover-programs.json")
    keys.update(c["hash"] for c in extra + read(CFG / "timing.json"))
    return keys, np.vstack([centers, [point(q["state"]) for q in extra]])


def inputs():
    rng = random.Random(346611)
    attempted = set()
    cases = []
    for i in range(84000):
        n = rng.randrange(19, 57)
        keys = [2] * n + [0] * rng.randint(0, 7)
        typ = i % 6
        if typ == 5:
            keys = (
                [2] * rng.randrange(2, 42)
                + [0] * rng.randrange(1, 14)
                + [1] * rng.randrange(2, 24)
                + [2] * rng.randint(1, 17)
                + [0] * rng.randint(1, 11)
            )
        elif typ in (3, 4):
            # An already initiated strike may resolve shortly after takeover.
            for j in range(rng.choice((4, 5, 6, 7))):
                d = rng.choice((0, 0, 0, 1, 2))
                span = rng.randint(1, 5)
                keys += [9 + d] + [d] * (span - 1) + [0] * (rng.randint(14, 24) - span)
            if rng.random() < 0.6:
                keys += [rng.choice((1, 2))] * rng.randrange(3, 18)
            keys += [9] + [0] * rng.randint(0, 10)
        else:
            for j in range(rng.choice((0, 1, 1, 2, 3))):
                d = rng.choice([0, 0, 1, 2])
                span = rng.randrange(1, 5)
                keys += [9 + d] + [d] * (span - 1) + [0] * (rng.randrange(13, 25) - span)
            if typ == 0:
                keys += [6] + [0] * rng.randint(6, 21)
            if typ < 2 or rng.random() < 0.6:
                keys += [rng.choice([6, 7, 8])] + [0] * rng.randint(22, 34)
            keys += [rng.choice([0, 1, 2])] * rng.randint(1, 27) + [0] * rng.randint(0, 15)
        h = keyhash(keys)
        if h in attempted:
            continue
        attempted.add(h)
        cases.append(dict(keys=keys, hash=h))
    return cases


def possible_follow(bank):
    n = len(bank[0])
    e = Engine(n, "cuda", repeat=1)
    e.load(bank)
    dead = torch.zeros(n, device="cuda", dtype=torch.bool)
    yes = dead.clone()
    for _ in range(12):
        f = e.tick(torch.zeros(n, dtype=torch.long, device="cuda"))[:, 0]
        strike = f[:, 35]
        other = torch.where(strike == 1, f[:, 24], f[:, 13])
        yes |= (~dead) & (strike > 0) & (strike < 3) & (other >= 1) & (other <= 45)
        dead |= strike > 0
    return yes


def generate():
    used, previous = existing()
    programs = [c for c in inputs() if c["hash"] not in used]
    pool = []
    for i in range(0, len(programs), 9000):
        q = programs[i : i + 9000]
        bank = prepare(q, "cuda", seed=415124, speeds=torch.tensor([[53, 57]] * len(q)))
        eligible = legal(bank).cpu().tolist()
        target = possible_follow(bank).cpu().tolist()
        for j, (c, s, w) in enumerate(
            zip(q, bank[0].cpu().numpy(), bank[1].cpu().numpy(), strict=True)
        ):
            if not eligible[j]:
                continue
            z = base_state(s, w)
            if z["dash"] or not -1400 < z["x"] < 7100:
                continue
            dx = [v - z["x"] for v in z["pos"]]
            threat = [
                46 - age
                for age, d, f in zip(z["wind"], dx, z["dir"], strict=True)
                if age > 0 and -0.60 <= (-d / 1000 - 0.067) * f <= 1.71
            ]
            eta = min(threat or [100])
            if target[j] or (
                min(z["hp"]) <= 10
                and max(z["wind"]) > 0
                and z["mode"] in (1, 2)
                and z["phase"] < 12
            ):
                g = "handover"
            elif min(z["hp"]) < 5:
                continue
            elif z["cd"] >= 13 and 4 <= eta <= 10:
                g = "tight"
            elif z["cd"] >= 8 and 11 <= eta <= 22:
                g = "escape"
            elif len(threat) == 2 and 6 <= eta <= 25:
                g = "cross"
            elif z["cd"] == 0 and 6 <= eta <= 15 and max(z["wind"]) >= 33:
                g = "late"
            elif (
                max(z["wind"]) == 0
                and min(z["hp"]) >= 34
                and z["cd"] == 0
                and len(c["keys"]) <= 80
                and not z["mode"]
            ):
                g = "early"
            else:
                continue
            pool.append(c | dict(state=z, group=g, eta=eta, passive=bool(target[j])))
    print(len(programs), len(pool), Counter(c["group"] for c in pool), flush=True)
    q = pool
    n = len(q)
    ok = torch.ones(n, device="cuda", dtype=torch.bool)
    opportunity = torch.zeros(n, device="cuda", dtype=torch.int32)
    for seed in DEV:
        b = prepare(q, "cuda", seed=seed)
        ok &= legal(b)
        opportunity += possible_follow(b).int()
    clean = [
        c | dict(support=int(t))
        for c, k, t in zip(pool, ok.cpu().tolist(), opportunity.cpu().tolist(), strict=True)
        if k
    ]
    print(
        "robust",
        len(clean),
        Counter(c["group"] for c in clean),
        Counter(c["support"] for c in clean if c["group"] == "handover"),
        flush=True,
    )
    selected = []
    reserved = []

    def choose(label, quotas):
        part = []
        for g, num in zip(GROUPS, quotas, strict=True):
            sub = [q for q in clean if q["group"] == g]
            print(label, g, num, flush=True)
            if g == "handover":
                sub.sort(
                    key=lambda q: (-q["support"], -abs(q["state"]["pos"][0] - q["state"]["pos"][1]))
                )
            for j in range(num):

                def cost(c, g=g, j=j):
                    z = c["state"]
                    if g == "handover":
                        return (
                            -c["support"] * 100
                            + (0 if c["passive"] else 5)
                            - abs(z["pos"][0] - z["pos"][1]) / 1500
                        )
                    if g == "early":
                        return abs(z["x"] - (-250 + j * 720)) / 1000 + abs(
                            z["face"] - (-1 if j % 2 else 1)
                        )
                    return (
                        abs(z["x"] - (2500, 3900, 5300, 4500)[j % 4]) / 2400
                        + abs(c["eta"] - {"tight": 8, "escape": 15, "cross": 18, "late": 11}[g])
                        * 0.1
                        + 0.22 * (z["face"] != (1 if j % 2 else -1))
                    )

                found = False
                for c in sorted(sub, key=cost):
                    center = point(c["state"])
                    if reserved and (abs(np.asarray(reserved) - center) < 1).all(axis=1).any():
                        continue
                    if (abs(previous - center) < 1).all(axis=1).any():
                        continue
                    reserved.append(center)
                    selected.append(c)
                    part.append(
                        c
                        | dict(
                            name=f"{label}-{len(part):02d}-{g}",
                            split=label,
                            seed=SEEDS[len(part) % len(SEEDS)],
                            lead=0,
                            cohort="continuous"
                            if g == "early"
                            else "handover"
                            if g == "handover"
                            else "pressure",
                        )
                    )
                    found = True
                    break
                if not found:
                    print("insufficient unique", label, g, j, flush=True)
                    break
        return part

    exam = choose("test", (3, 3, 3, 3, 6, 6))
    val = choose("validation", (6, 6, 6, 6, 4, 4))
    assert (
        sum(x["cohort"] == "pressure" for x in exam) >= 12
        and sum(x["cohort"] == "handover" for x in exam) >= 4
    )
    train = []
    counts = Counter()
    bidden = {q["hash"] for q in selected}
    refs = np.array(reserved)
    for q in clean:
        g = q["group"]
        if counts[g] >= 550 or q["hash"] in bidden:
            continue
        if (abs(refs - point(q["state"])) < 1).all(1).any():
            continue
        train.append(q | dict(name=f"train-{len(train):04d}-{g}", split="train", lead=0))
        counts[g] += 1
    print(
        "sets",
        len(train),
        len(val),
        len(exam),
        [(q["name"], q["eta"], q["support"]) for q in exam],
        flush=True,
    )
    for f, d in (("blind", exam), ("train", train), ("validation", val)):
        write(CFG / f"{f}.json", d)
    write(
        CFG / "screen.json",
        dict(
            programs=len(programs),
            eligible=n,
            robust=len(clean),
            screen_seeds=DEV,
            partitions=counts,
            method="legal player inputs; no policy used. 12-tick passive continuation under development seeds estimates survivor-warning opportunity only.",
        ),
    )
    verify_split(OUT / "results")


def verify_split(folder):
    used, previous = existing()
    result = []
    for group in ("train", "validation", "blind"):
        pts = []
        for q in read(CFG / f"{group}.json"):
            h = keyhash(q["keys"])
            assert h == q["hash"] and h not in used
            used.add(h)
            p = point(q["state"])
            if group != "train":
                assert not (abs(previous - p) < 1).all(1).any()
                assert all(np.max(abs(np.asarray(v) - p)) >= 1 for v in pts)
            pts.append(p)
            result.append(
                dict(
                    split=group,
                    name=q["name"],
                    prefix=h,
                    group=q["group"],
                    support=q["support"],
                    eta=q["eta"],
                    **q["state"],
                )
            )
        previous = np.vstack((previous, pts))
    csvout(folder / "split.csv", result)


if __name__ == "__main__":
    generate()
