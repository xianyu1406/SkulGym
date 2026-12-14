"""Second, state-separated battery on the long-cooldown subgroup. No policy is imported."""

import numpy as np
from common41 import OUT, CFG, OLD, read, write, keyhash, sha
from partition import describe, point, prior
from seal41 import verify, now
import random


def additions():
    old, review = prior()
    prior_sets = read(CFG / "train.json") + read(CFG / "validation.json") + read(CFG / "blind.json")
    points = np.array(
        [point(x["state"]) for x in prior_sets] + [point(z) for z in describe(old + review)]
    )
    used = {keyhash(q["keys"]) for q in old + review + prior_sets}
    pool = []
    for n in range(19, 52, 2):
        for wait in (5, 8, 11, 14, 17, 20, 23):
            for m in (1, 2):
                for delay in (0, 3, 5):
                    for k in (3, 6, 9, 12):
                        if k + delay > wait:
                            continue
                        keys = (
                            [2] * n
                            + [0] * 2
                            + [6]
                            + [0] * (23 + delay)
                            + [m] * k
                            + [0] * (wait - k - delay)
                        )
                        if keyhash(keys) in used:
                            continue
                        used.add(keyhash(keys))
                        pool.append(dict(keys=keys, hash=keyhash(keys)))
    # The single-dash family is almost entirely covered by training bins.
    # Add legal reversals, chained dashes and attacks before the dash.
    for n in range(17, 60, 2):
        for age in (5, 8, 11, 14, 17, 20, 23):
            for gap in (7, 12, 18, 22):
                for m in (0, 1, 2):
                    tracks = [
                        [2] * n + [0] * 2 + [6] + [0] * (gap - 1) + [7] + [0] * 23 + [m] * age,
                        [2] * n + [9] + [0] * (gap + 8) + [7] + [0] * 23 + [m] * age,
                        [2] * n + [9] + [0] * (gap + 8) + [8] + [0] * 23 + [m] * age,
                        [2] * n + [1] * gap + [2] * 3 + [8] + [0] * 23 + [m] * age,
                    ]
                    for keys in tracks:
                        if keyhash(keys) in used:
                            continue
                        used.add(keyhash(keys))
                        pool.append(dict(keys=keys, hash=keyhash(keys)))
    options = []
    for q, z in zip(pool, describe(pool), strict=True):
        if z["player"] != 100 or not 17 <= z["cd"] <= 37 or z["x"] >= 7400:
            continue
        danger = [(46 - a, i) for i, a in enumerate(z["wind"]) if a]
        eta, i = min(danger, default=(100, 0))
        if not 5 <= eta <= 25 or abs(z["pos"][i] - z["x"]) > 1950:
            continue
        options.append(q | dict(state=z, eta=eta))
    selected = []
    for j, (cd, eta) in enumerate(
        ((19, 6), (21, 12), (24, 16), (27, 8), (29, 17), (32, 11), (34, 19), (36, 23))
    ):
        options.sort(
            key=lambda q: (
                abs(q["state"]["cd"] - cd)
                + abs(q["eta"] - eta)
                + 2 * (q["state"]["face"] != (-1 if j % 2 else 1))
            )
        )
        q = next(q for q in options if not np.any((np.abs(points - point(q["state"])) < 1).all(1)))
        points = np.vstack([points, point(q["state"])])
        selected.append(q | dict(name=f"new-cold{j}", group="long_cd", seed=(565, 490)[j % 2]))
    return selected


def seal():
    lock = verify()
    file = OUT / "extra-lock.json"
    if file.exists():
        raise FileExistsError(file)
    new = additions()
    order = []
    for rep in (1, 2):
        for q in new:
            for b in ("near", "far"):
                for arm in ("champion", "extra"):
                    order.append(
                        dict(
                            name=q["name"],
                            rep=rep,
                            seed=q["seed"],
                            hash=q["hash"],
                            policy="agent",
                            arm=arm,
                            binding=b,
                            group="long_cd",
                            cohort="new",
                        )
                    )
    random.Random(746129).shuffle(order)
    for t in read(OUT / "order.json"):
        if t["policy"] == "agent":
            order.append(t | dict(arm="extra", cohort="opened", baseline=t["id"]))
    for t in read(OUT / "legacy-order.json")["order"]:
        if t["group"] == "ready":
            order.append(t | dict(arm="extra", cohort="legacy", baseline=t["id"]))
    dest = OUT / "train/safe-2179"
    assert read(dest / "settings.json")["extra"]
    write(
        file,
        dict(
            locked=now(),
            reason="same-seed full-feature control. Primary ranking is immutable; new battery reported separately.",
            actor=lock["actor"],
            extra=sha(dest / "actor.npz"),
            torch=sha(dest / "agent.pt"),
            runner=sha(CFG.parents[1] / "calibration/v41/extra_live.py"),
            initial=new,
            order=[t | dict(id=i) for i, t in enumerate(order)],
        ),
    )
    print(len(order), [(q["state"]["x"], q["state"]["cd"], q["eta"]) for q in new])


if __name__ == "__main__":
    seal()
