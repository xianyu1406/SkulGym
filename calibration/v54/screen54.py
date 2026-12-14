"""Unscored reachability and observation-space split; held-out game commands start after the prefix."""

from common54 import *
from score52 import bind
from pilot52 import sense_real


def roster(s, mode):
    same = [
        v
        for v in entities(s)
        if abs(v["dy"]) < 0.15 and v["kind"] in ("CarleonRecruit", "CarleonArcher", "Ent")
    ]
    order = sorted(same, key=lambda v: abs(v["dx"]))
    if mode == "mixed":
        goals = [v for v in order if v["kind"] == "CarleonRecruit"][:2] + [
            v for v in order if v["kind"] == "CarleonArcher"
        ][:1]
        return [v["uid"] for v in goals]
    if mode == "floor":
        return [v["uid"] for v in order[:3]]
    if mode == "all_three":
        return [v["uid"] for v in sorted(entities(s), key=lambda v: abs(v["dx"]))[:3]]
    if mode in ("high", "beyond"):
        candidates = [
            v
            for v in entities(s)
            if (
                v["kind"] == "ForestKeeper"
                if mode == "high"
                else v["kind"] == "Ent" and v["dx"] > 9
            )
        ]
        return [min(candidates, key=lambda v: abs(v["dx"]))["uid"]] if candidates else []
    raise KeyError(mode)


def screen(sess, env, t, emit):
    from capture54 import ready, send54

    s = ready(sess, env, t["seed"])
    ids = bind(s) if t["panel"] == "A" else roster(s, t["task"])
    t.update(map=s["map"], ids=ids)
    emit("spawn", state=s, ids=ids)
    if t["map"] != t["room"] or len(ids) != t["count"]:
        return "binding"
    for k in t["keys"]:
        s = send54(sess, s, k)
        emit("prep", key=k, state=s)
    e = {v["uid"]: v for v in entities(s)}
    t.update(
        loss=s["taken"],
        x=round(s["x"], 4),
        cd=round(s["dashCd"] * 42),
        hp=[e[x]["hp"] if x in e else 0 for x in ids[:3]],
        warn=[
            round(105 * e[x]["age"]) if x in e and e[x]["clip"] == "Attack" else 0 for x in ids[:3]
        ],
    )
    if s["taken"] or s["blocked"] or not s["grounded"] or not all(t["hp"]):
        return "invalid"
    return "ready"


def task(z, name, keys, kind, panel, mode="floor", arm="screen", limit=720):
    count = (4 if z == 17 else 8) if panel == "A" else 1 if mode in ("high", "beyond") else 3
    room = {
        17: "06",
        694: "24",
        729: "05",
        6: "29",
        336722: "17",
        471710: "25",
        448377: "16",
        494372: "26",
        113100: "33",
    }[z]
    return dict(
        seed=z,
        name=name,
        keys=keys,
        group=kind,
        room=room + "(Clone)",
        panel=panel,
        arm=arm,
        count=count,
        task=mode,
        hash=digest(keys),
        lead=0,
        rep=1,
        limit=limit,
    )


def candidates():
    a = []
    b = []

    def add(k, z, q, g):
        v = a if k == "A" else b
        v.append(task(z, k + f"{len(v):02d}", q, g, k, "mixed" if z == 6 else "floor"))

    for d, m, n in [
        (1, 4, 19),
        (1, 9, 23),
        (1, 13, 14),
        (1, 15, 19),
        (1, 18, 10),
        (1, 22, 12),
        (2, 7, 28),
        (2, 17, 17),
        (2, 23, 14),
        (2, 34, 16),
        (2, 41, 12),
        (2, 45, 13),
        (2, 48, 17),
        (2, 51, 16),
        (2, 54, 12),
    ]:
        add("A", 17, [0] * n + [d] * m, "natural" if m < 30 else "ledge")
    for d, n, t in [(1, 13, 29), (1, 25, 26), (2, 18, 18), (2, 26, 33), (2, 13, 25)]:
        add("A", 17, [0] * 5 + [d] * n + [6 + d] + [0] * 15 + [6 + d] + [0] * t, "cooldown")
    for d, n, t in [(1, 41, 30), (2, 37, 57), (2, 30, 61), (1, 20, 70)]:
        add("A", 17, [d] * n + [3 - d] * t, "overlap")
    for n, k in [(67, 17), (90, 6), (98, 11), (109, 7), (117, 5), (114, 12), (81, 17)]:
        add("A", 694, [2] * n + [0] * k, "melee")
    for n, k in (
        (6, 9),
        (25, 9),
        (44, 6),
        (68, 0),
        (80, 8),
        (89, 0),
        (94, 0),
        (99, 0),
        (84, 14),
        (101, 1),
        (88, 10),
    ):
        add("B", 6, [0] * k + [2] * n, "approach" if n < 80 else "close")
    for n, d, k in [(46, 8, 24), (51, 8, 30), (59, 8, 21), (63, 8, 14), (71, 8, 13), (81, 8, 6)]:
        add("B", 6, [2] * n + [d] + [0] * 15 + [d] + [0] * k, "dash")
    for n, k in ((74, 24), (78, 25), (80, 20), (85, 16), (83, 18), (76, 28)):
        add("B", 6, [2] * n + ([11] + [0] * 7) * (k // 8) + [0] * (k % 8), "finish")
    for z, d, n, k in [
        (17, 1, 11, 37),
        (17, 2, 26, 38),
        (17, 1, 21, 49),
        (17, 2, 33, 33),
        (17, 2, 9, 73),
        (694, 2, 52, 29),
        (694, 2, 87, 12),
        (694, 2, 105, 5),
        (694, 2, 118, 7),
    ]:
        add("B", z, [d] * n + [0] * k, "upper" if z == 17 else "melee")
    for n, k in ((94, 94), (106, 91), (111, 81)):
        add("B", 694, [2] * n + ([9] + [0] * 7) * (k // 8) + [0] * (k % 8), "finish")
    used = {
        digest(x["keys"])
        for base, names in [
            (V53, ["screen", "timing", "coastscreen"]),
            (V52, ["screen", "timing", "dev"]),
        ]
        for name in names
        for x in read(base / (name + "-order.json"))
    }
    plan = []
    for q in a + b:
        if q["hash"] not in used:
            plan.append(q)
        used.add(q["hash"])
    random.Random(54006).shuffle(plan)
    write(OUT / "screen-order.json", plan)
    print(len(plan))


if __name__ == "__main__":
    candidates()
