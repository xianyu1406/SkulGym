"""Measure action conflicts, resource opportunities and received damage in natural development."""

from basech import *
from inspectch import sample
from collections import deque


def analyze(n, ids=None):
    result = LOG / "diagnosis" / n / "receipts"
    if result.exists():
        raise FileExistsError(result)
    events = []
    drops = []
    fights = []
    for row in runs(n):
        if row["status"] == "technical" or (ids is not None and row["id"] not in ids):
            continue
        by_room = {x["room"]: x for x in row["regions"]}
        tag = (n, row["id"])
        inputs = deque(maxlen=12)
        active = None
        old = set()
        known = {}
        recent = {}
        memory = Counter()
        items = {}
        status = []
        for t, s, d, f in sample(n, row["id"], None):
            i = s["room"]
            r = by_room.get(i, {})
            z = f["state"]
            b = f["ledger"]
            if not r or s["map"] != r["map"] or not s["map"]:
                continue
            meta = dict(name=n, id=row["id"], room=i, map=s["map"], type=r["kind"], t=t)
            if i != active:
                active = i
                known = {}
                inputs.clear()
                recent = {}
                memory = Counter()
            visible = entities(s)
            known.update({a["uid"]: a for a in visible})
            if t == d["t"]:
                inputs.append(
                    (
                        t,
                        s["dashReady"],
                        d["code"],
                        d["task"],
                        d.get("defense", "none"),
                        s["motionClip"],
                        s["dashCd"],
                    )
                )
            for a in obj(s):
                if a["category"] != "Potion" or not a["active"]:
                    continue
                key = (i, a["name"], round(a["x"]))
                gap = math.hypot(a["dx"], a["dy"])
                if key not in items:
                    items[key] = meta | dict(
                        observed=a["name"],
                        initial=s["hp"],
                        cap=s["maxHp"],
                        x=round(a["x"], 2),
                        y=round(a["y"], 2),
                        min_dist=100,
                        near_heal=0,
                        accessible=False,
                        active=0,
                    )
                p = items[key]
                p["last"] = t
                p["active"] += 1
                p["min_dist"] = min(round(gap, 2), p["min_dist"])
                if s["hp"] < s["maxHp"] - 5 and abs(a["dy"]) < 0.95 and abs(a["dx"]) < 6:
                    p["accessible"] = True
                if gap < 1.9 and f["heal"]:
                    p["near_heal"] += f["heal"]
            for e in b["contacts"]:
                if not e["damage"] and not e["evaded"] and not e["absorbed"]:
                    continue
                u = e["uid"]
                loc = known.get(u)
                latent = None
                if not loc:
                    options = [
                        a
                        for a in visible
                        if abs(a["x"] - e["event_x"]) < 0.31
                        and abs(a["y"] + 1 - e["event_y"]) < 0.55
                        and a["clip"]
                    ]
                    if len(options) == 1:
                        latent = options[0]
                a = loc or latent or {}
                arm = [v for v in inputs if 1 <= t - v[0] <= 12]
                avail = any(r[1] for r in arm)
                issued = any(6 <= r[2] <= 8 for r in arm)
                used_attack = any(9 <= r[2] <= 11 for r in arm)
                in_skill = any(r[5] == "Skill" for r in arm)
                locked = bool(not avail and in_skill)
                if e["evaded"]:
                    reason = "verified-evade"
                elif issued:
                    reason = "dash-pressed"
                elif avail:
                    reason = "ready"
                elif locked:
                    reason = "cast"
                elif any(r[6] > 0 for r in arm):
                    reason = "cooldown"
                else:
                    reason = "not-ready"
                events.append(
                    meta
                    | dict(
                        origin=loc["kind"] if loc else "unbound",
                        proposed=latent["kind"] if latent else "",
                        source=u,
                        relation="bound" if loc else "coincident" if latent else "unresolved",
                        seen_hits=memory[u],
                        damage=e["damage"],
                        channel=e["channel"],
                        shape=e["shape"],
                        absorbed=e["absorbed"],
                        evaded=int(e["evaded"]),
                        clip=a.get("clip", ""),
                        age=a.get("age"),
                        face=a.get("face"),
                        dx=a.get("dx"),
                        dy=a.get("dy"),
                        hp=s["hp"],
                        items=tuple(s["items"]),
                        mode=s["motionClip"],
                        input=d["nav"],
                        defense=d.get("defense"),
                        ready=avail,
                        skill=in_skill,
                        attack=used_attack,
                        dash=issued,
                        context=reason,
                        air=not s["grounded"],
                        velocity=s["vy"],
                        trail=typed(arm),
                    )
                )
                memory[u] += e["damage"] > 0
        drops.extend(items.values())
        for j in row["regions"]:
            phases = [v for v in events if (v["name"], v["id"]) == tag and v["room"] == j["room"]]
            fights.append(
                dict(
                    name=n,
                    id=row["id"],
                    room=j["room"],
                    map=j["map"],
                    type=j["kind"],
                    duration=j["duration"],
                    hp=j["entry"]["hp"],
                    loss=j["loss"],
                    heal=j["heal"],
                    shields=j["shield"],
                    dealt=j["output"],
                    n=len(phases),
                    n_evade=sum(f["evaded"] for f in phases),
                    repeat=sum(q["damage"] for q in phases if q["seen_hits"]),
                    ready=sum(q["damage"] for q in phases if q["ready"]),
                    unclaimed=sum(
                        1
                        for p in items.values()
                        if p["room"] == j["room"] and p["accessible"] and not p["near_heal"]
                    ),
                )
            )
    result.mkdir(parents=True)
    for name, data in [("damage", events), ("potions", drops), ("rooms", fights)]:
        if data:
            csvout(result / (name + ".csv"), data)
    print(
        n,
        "damage contacts",
        len(events),
        "rooms",
        len(fights),
        "qualifying potion traces",
        len(drops),
        flush=True,
    )


def comparison(names):
    stats = Counter()
    origins = defaultdict(Counter)
    for n in names:
        file = LOG / "diagnosis" / n / "receipts" / "damage.csv"
        if not file.exists():
            continue
        for row in csvread(file):
            if row["type"] in ("mid", "boss"):
                continue
            origin = row["proposed"] or row["origin"]
            loss = float(row["damage"])
            stats[origin] += loss
            origins[origin][row["context"]] += loss
            if int(row["evaded"]):
                origins[origin]["count_evaded"] += 1
    for k, v in stats.most_common(12):
        print(k, round(v), dict(origins[k]), flush=True)


if __name__ == "__main__":
    for n in sys.argv[1:]:
        analyze(n)
    comparison(sys.argv[1:])
