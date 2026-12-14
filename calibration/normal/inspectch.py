"""Offline diagnostics. Never imported into a controller."""

from basech import *
from surface55 import ANGLES
from ledger56 import account


def sample(name, index, root=PREV):
    f = (root / name if root else batch(name)) / f"{index:04d}.jsonl.gz"
    now = -1
    for e in stream(f):
        if e["kind"] == "intro":
            continue
        if e["kind"] == "spawn":
            s = e["state"]
            now = 0
            live = {}
        if e["kind"] == "decision":
            live = e
        if e["kind"] == "frame":
            yield now, s, live, e
            s = e["state"]
            now += 1


def framegroup(s):
    x, y = s["footX"], s["footY"]
    it = iter(s["localSurface"])
    for i, v, k in zip(it, it, it):
        a, b = ANGLES[int(i)]
        yield x + a * v * 0.001, y + s["bodyHeight"] / 2 + b * v * 0.001, int(k)


def base_record(name, index, old=True, end=4000, stride=160, start=0):
    stages = Counter()
    surfaces = defaultdict(Counter)
    spawns = {}
    avoid = Counter()
    actual = Counter()
    rises = []
    flow = []
    frames = []
    events = []
    p = 0
    route = Counter()
    umin = math.inf
    for t, s, d, e in sample(name, index, PREV if old else None):
        if e.get("transition") or t > end:
            break
        if t < start:
            continue
        if t == start:
            print(
                name,
                index,
                s["map"],
                "start",
                s["footX"],
                s["footY"],
                "gates",
                [(round(v["x"], 1), round(v["y"], 1)) for v in obj(s) if v["gate"]],
            )
        if t % 3 == 0:
            for x, y, k in framegroup(s):
                if k not in (1, 2, -2):
                    continue
                surfaces[round((y + (0.12 if k == -2 else 0)) * 4) / 4, k][round(x * 4) / 4] += 1
        for a in entities(s):
            if a["uid"] not in spawns:
                spawns[a["uid"]] = [
                    a["kind"],
                    t,
                    round(a["x"], 1),
                    round(a["y"], 1),
                    round(a["hp"]),
                    round(a["maxhp"]),
                ]
        post = e["state"]
        if e["loss"]:
            for q in e["ledger"]["contacts"]:
                if q["damage"]:
                    key = (q["uid"], round(q["event_x"], 1), round(q["event_y"], 1))
                    avoid[key] += q["damage"]
                    actual[key, round(post["footY"], 1)] += 1
        if post["vy"] > 16 and s["vy"] < 15:
            rises.append((t, *(round(s[z], 1) for z in ["footX", "footY"]), round(post["vy"], 2)))
        if t % stride == 0:
            a = next((q for q in entities(s) if q["uid"] == d.get("slot")), None)
            target = (round(a["x"], 1), round(a["y"], 1)) if a else d["task"]
            flow.append(
                (
                    t,
                    round(s["footX"], 1),
                    round(s["footY"], 1),
                    d["nav"],
                    target,
                    len(entities(s)),
                    int(s["hp"]),
                )
            )
        route[d["nav"]] += 1
        if t % 4 == 0:
            frames.append(
                (
                    t,
                    s["footX"],
                    s["footY"],
                    s["vy"],
                    s["grounded"],
                    s["motionClip"],
                    s["dashReady"],
                    d["code"],
                    d["task"],
                    d["nav"],
                    d.get("slot"),
                    s["hp"],
                )
            )
    print("actors", list(spawns.values()))
    print("contacts", avoid.most_common(9), "impulses", rises[:9])
    desc = []
    for (y, k), row in sorted(surfaces.items(), reverse=True):
        xs = sorted(x for x, m in row.items() if m >= 2)
        if len(xs) < 2:
            continue
        blocks = []
        for x in xs:
            if blocks and x - blocks[-1][1] < 0.86:
                blocks[-1][1] = x
            else:
                blocks.append([x, x])
        if k != -2 or not any(abs(y - v[0]) <= 0.35 and v[1] == 2 for v in surfaces):
            desc.append(
                str(y)
                + {1: "#", 2: "=", -2: "?"}[k]
                + ",".join(f"[{a},{b}]" for a, b in blocks[:8])
            )
    print(" ".join(desc))
    print(route.most_common(8))
    print(" ".join(f"{t}({x},{y}){z}→{g}/{n}/{hp}" for t, x, y, z, g, n, hp in flow))


if __name__ == "__main__":
    base_record(*sys.argv[1:])
