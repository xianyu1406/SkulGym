"""Prospective assignment, signed twice, before learning and before deployment."""

from common53 import *
from pilot52 import sense_real
import random

HELD = [0, 1, 4, 5, 7, 8, 9, 12, 13, 17, 18, 25, 27, 29, 31, 34, 35, 39, 42, 44]
MORE = [2, 3, 10, 11]
ARMS = ["urgent", "all", "rule", "neural", "masked"]


def point(path):
    rows = stream(path)
    start = next(rows)
    ids = start["ids"]
    s = start["state"]
    x = s["x"]
    for q in rows:
        if q["kind"] != "prep":
            break
        s = q["state"]
    raw = sense_real(s, ids)
    return (
        s["map"],
        round(10 * (s["x"] - x)),
        s["facing"],
        round(s["dashCd"] * 14),
        s["motionClip"],
        tuple(
            (
                round(o["dx"] * 3),
                round(o["hp"] / 5),
                o["face"],
                round(o["progress"] * 20) if o["action"] == "Attack" else 0,
            )
            if o
            else None
            for o in raw["objects"][:3]
        ),
        tuple(
            sorted(
                (round(o["vx"], 2), round(o["vy"], 2), round((o["x"] - s["x"]) * 2))
                for o in s["orbs"]
            )
        ),
    )


def order(cases, arms, seed):
    rng = random.Random(seed)
    result = []
    for r in (1, 2, 3):
        block = [t | dict(arm=a, rep=r) for t in cases for a in arms]
        rng.shuffle(block)
        result += block
    return result


def split():
    m = read(OUT / "screen/session.json")
    check(m)
    prior = set()
    for part in ["screen", "dev"]:
        for t in read(V52 / part / "session.json")["trials"]:
            if t["status"] in ("clean", "damaged", "ready"):
                prior.add(point(V52 / part / t["file"]))
    catalog = {
        q["name"]: q
        for q in read(OUT / "screen-order.json")
        if q["rep"] == 1 and q["arm"] == "screen"
    }
    groups = {}
    screen = []
    for t in m["trials"]:
        if t["arm"] == "idle":
            continue
        h = point(OUT / "screen" / t["file"])
        groups.setdefault(t["name"], set()).add(h)
        screen.append(
            dict(
                name=t["name"],
                rep=t["rep"],
                status=t["status"],
                hash=t["hash"],
                cluster=h,
                legacy=h in prior,
            )
        )
    select = []
    for i in HELD + MORE:
        name = f"N{i:02d}"
        assert not (groups[name] & prior), name
        assert all(v["status"] == "ready" for v in screen if v["name"] == name)
        prior |= groups[name]
        select.append(catalog[name])
    csvout(OUT / "clusters.csv", screen)
    test = select[: len(HELD)]
    return test, order(test, ARMS, 531021), order(select[len(HELD) :], ARMS, 531022)


def preregister():
    if (OUT / "protocol.json").exists():
        raise FileExistsError("already registered")
    test, sched, more = split()
    write(CFG / "exam.json", test)
    write(OUT / "exam-order.json", sched)
    write(OUT / "supplement-order.json", more)
    follow = []
    for t in test:
        if t["name"] in ("N04", "N07", "N18", "N31", "N35", "N42"):
            follow.extend([t | dict(arm=a) for a in ["urgent", "neural"]])
    write(OUT / "follow-order.json", follow)
    write(
        OUT / "protocol.json",
        dict(
            when=now(),
            keys=[q["name"] for q in test],
            arms=ARMS,
            reps=3,
            lead=0,
            horizon=720,
            groups=dict(
                continuous=[0, 1, 4, 5, 7, 8, 9],
                other06=[12, 13, 17, 18, 25],
                pressure24=[27, 29, 31, 34, 35, 39, 42, 44],
            ),
            preconditions="No damage before handoff. Keep all assignments. No resampling. First 3 stable spawn identities. Death needs positive damage and callback. Keep all incoming damage.",
            primary="Keeper and total HP in 06, all assigned clean kills. Preserve kill rate, post-first safety and 24. Wins/ties/losses by prefix and repetition, also aggregated by prefix.",
            risk="Each launched shot once with a stationary 12-tick .30 forecast before contact, or confirmed contact. Any risk = union of those and individual melee contacts. Do not count repeated frames as independent.",
            additional="Run supplemental panel separately if fewer than 30 distinct 06 dangerous projectiles in main live test or any arm fewer than four. Continue 12 separate trials with 150 neutral ticks post kill.",
            validation="Train in stochastic hazard snapshots on GPU. Held-out initial geometry, phase, direction and lead bands for model choice. Primary rank minimizes keeper damage, total damage, then edit cost; no live tuning.",
            secondary="Old/calibrated melee under matched schedule; paired same keys, one-time observed initial state, closed loop and passive controls. Match same actor within two ticks, one to one. Diagnostic leads only.",
            schedules={n: sha(OUT / (n + "-order.json")) for n in ("exam", "follow", "supplement")},
        ),
    )
    print("assigned", len(sched), len(follow), len(more))


if __name__ == "__main__":
    preregister()
