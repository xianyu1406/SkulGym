"""A separately sealed, outcome-blind pressure battery; never added to the primary denominator."""

import random, sys
import numpy as np
import torch
from common51 import (
    OUT,
    CFG,
    ROOT,
    read,
    write,
    now,
    sha,
    keyhash,
    verify,
    validate,
    manifest,
    POLICIES,
)
from batch5 import prepare, legal
from design51 import old, point, base_state, screen
from teacher51 import perturb

ARMS = (*POLICIES, "hold_active", "cost_active", "idle")
SEEDS = (565, 490, 476, 551, 462, 298, 312, 387)


def predecessors():
    used, archive = old()
    current = [q for name in ("train", "val", "blind") for q in read(CFG / (name + ".json"))]
    used.update(
        keyhash(q["keys"]) for q in current + read(CFG / "programs.json") + read(CFG / "stability.json")
    )
    # Include all earlier reservations and the perturbed demonstration streams.
    allpoints = [archive, np.asarray([point(q["state"]) for q in current])]
    for k in range(5):
        tasks = [perturb(q, k) for q in read(CFG / "train.json")]
        used.update(q["hash"] for q in tasks)
        s, w, _ = prepare(tasks, "cpu", seed=461113 + 71 * k)
        allpoints.append(
            np.array([point(base_state(x, y)) for x, y in zip(s.numpy(), w.numpy(), strict=True)])
        )
    return used, np.vstack(allpoints)


def allocate():
    used, centers = predecessors()
    pool = []
    rng = random.Random(222917)
    for j in range(39000):
        n = rng.randrange(19, 57)
        keys = [2] * n + [0] * rng.randrange(2, 6)
        count = rng.choice((0, 1, 1, 2, 3, 4, 4, 5))
        for h in range(count):
            key = rng.choice((0, 1, 2))
            span = rng.randrange(2, 6)
            keys += [9 + key] + [key] * (span - 1) + [0] * (rng.randint(14, 23) - span)
        if j % 4 != 0:
            d = rng.choice((1, 2))
            wait = rng.randint(5, 24)
            if j % 4 == 2:
                keys += [6] + [0] * rng.randrange(7, 20)
            keys += (
                [d + 6]
                + [0] * (23 + rng.randint(0, 3))
                + [rng.choice((1, 2))] * wait
                + [0] * rng.randint(0, 8)
            )
        else:
            keys += [rng.choice((1, 2))] * rng.randint(4, 21) + [0] * rng.randint(1, 30)
        code = keyhash(keys)
        if code in used:
            continue
        used.add(code)
        pool.append(dict(keys=keys, hash=code))
    b = prepare(pool, "cuda", 31769, speeds=torch.tensor([[53, 57]] * len(pool)))
    buckets = {}
    for c, s, w in zip(pool, b[0].cpu().numpy(), b[1].cpu().numpy(), strict=True):
        z = base_state(s, w)
        if not 1200 < z["x"] < 6800 or min(z["hp"]) < 5 or z["player"] != 100 or z["dash"]:
            continue
        dist = [a - z["x"] for a in z["pos"]]
        risk = [
            (46 - age, j)
            for j, age in enumerate(z["wind"])
            if age and -0.57 <= (-dist[j] / 1000 - 0.067) * z["dir"][j] <= 1.63
        ]
        near = int(abs(dist[0]) > abs(dist[1]))
        if not risk:
            continue
        tick, slot = min(risk)
        if z["cd"] >= 14 and 6 <= tick <= 17 and abs(dist[slot]) < 1410:
            group = "tight" if tick <= 10 else "edge"
        elif (
            z["hp"][near] <= 15
            and z["wind"][1 - near]
            and abs(dist[near]) < 1550
            and abs(dist[1 - near]) > 1500
            and tick >= 10
        ):
            group = "trade"
        elif min(z["hp"]) <= 10 and tick >= 12 and abs(dist[0] - dist[1]) > 1550:
            group = "finish"
        else:
            continue
        buckets.setdefault(group, []).append(c | dict(state=z, eta=tick, group=group))
    print("candidate counts", {k: len(v) for k, v in buckets.items()}, flush=True)
    trials = [c for v in buckets.values() for c in v]
    ok = screen(trials, "cuda", seeds=(812881, 812882, 812883, 812884, 812885, 812886))
    items = []
    for g in ("tight", "edge", "trade", "finish"):
        source = [t for t, k in zip(trials, ok, strict=True) if k and t["group"] == g]
        for j in range(2):

            def cost(t, j=j, g=g):
                z = t["state"]
                return (
                    abs(z["x"] - (3300 if j == 0 else 5300)) / 1600
                    + abs(t["eta"] - {"tight": 8, "edge": 13, "trade": 14, "finish": 20}[g]) * 0.2
                    + (min(z["hp"]) * 0.08 if g in ("trade", "finish") else 0)
                )

            chosen = None
            for q in sorted(source, key=cost):
                v = point(q["state"])
                if not ((abs(centers - v) < 1).all(1).any()):
                    chosen = q
                    centers = np.vstack((centers, v))
                    break
            if chosen is None:
                raise ValueError((g, len(source)))
            i = len(items)
            items.append(chosen | dict(name=f"pressure-{i}-{g}", seed=SEEDS[i], split="pressure"))
    return items


def assign(items):
    order = []
    rng = random.Random(549130)
    for rep in range(1, 4):
        batch = []
        for q in items:
            for arm in ARMS:
                op = {"hold_active": "opening", "cost_active": "active"}.get(arm, arm)
                batch.append(
                    dict(
                        name=q["name"],
                        hash=q["hash"],
                        group=q["group"],
                        rep=rep,
                        seed=q["seed"],
                        arm=arm,
                        policy=op,
                        cohort="pressure",
                        lead=0,
                        limit=104 if arm == "idle" else 720,
                    )
                )
        rng.shuffle(batch)
        order.extend(batch)
    return [r | dict(id=i) for i, r in enumerate(order)]


def seal():
    lock = verify()
    if (OUT / "pressure-lock.json").exists():
        raise FileExistsError("already frozen")
    items = allocate()
    write(OUT / "pressure-programs.json", items)
    write(OUT / "pressure-order.json", assign(items))
    files = [
        OUT / "pressure-programs.json",
        OUT / "pressure-order.json",
        ROOT / "calibration/v51/live_pressure.py",
        ROOT / "calibration/v51/stress51.py",
        OUT / "freeze.json",
    ]
    write(
        OUT / "pressure-lock.json",
        dict(
            locked=now(),
            files=lock["files"] | manifest(files),
            sim_seeds=[316991, 501919, 279371],
            low=lock["low"],
            selectors=lock["selectors"],
            reason="Separate ostensible ceiling follow-up. Select by reachable opening geometry only. No test-score driven selection.",
            variants="hold_active uses identical scorer once, cost_active adds 0.35 threshold or 0.7 within one decision, zero under imminent threat. Other arms unchanged.",
        ),
    )
    print([(c["name"], c["eta"], c["state"]["hp"], c["state"]["cd"]) for c in items])


if __name__ == "__main__":
    seal()
