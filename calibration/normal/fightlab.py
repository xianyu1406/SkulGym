"""Per-actor causal animation and contact timeline for large fights.
Use actor and room as identity, preserve first reported capacity separately
from the settled maximum and all real damage/health events.
"""

from basech import *
from inspectch import sample
from outledger import adjusted
from statistics import median
from collections import defaultdict, Counter


def process(n, i, room, label):
    r = runs(n, False)[i]
    assert sha(batch(n) / r["file"]) == r["sha256"]
    root = LOG / "encounters" / n / str(i) / (str(room) + "-" + label)
    root.mkdir(exist_ok=False, parents=True)
    z = next(v for v in r["regions"] if v["room"] == room)
    seal(
        root / "evidence.json",
        dict(
            n=n,
            i=i,
            room=room,
            location=z["map"],
            source=r["sha256"],
            tool=sha(Path(__file__)),
            started=z["start"],
            ended=z["end"],
        ),
    )
    actors = {}
    segments = []
    contacts = []
    output = []
    gains = []
    active = {}
    pose = {}
    path = []
    action = Counter()
    last = {}
    clocks = defaultdict(list)

    def rel(q):
        return round(q, 4)

    for t, s, d, e in sample(n, i, None):
        if t < z["start"]:
            continue
        if t >= z["end"]:
            break
        if s["room"] != room:
            continue
        pool = entities(s)
        if t == d["t"]:
            action[(d["task"], d["code"], d.get("defense", d["nav"]))] += 1
        if e["state"]["hp"] != s["hp"] or e["ledger"]["shield"] > 0 or e["ledger"]["heal"]:
            gains.append(
                dict(
                    t=t + 1,
                    hp=s["hp"],
                    after=e["state"]["hp"],
                    debit=e["ledger"]["damage"],
                    healing=e["ledger"]["heal"],
                    shield=e["ledger"]["shield"],
                    gear=" ".join(s["items"]),
                )
            )
        for j, a in enumerate(pool):
            uid = a["uid"]
            sig = a["kind"]
            clip = a["clip"] or "-"
            rate = a["age"] or 0
            health = a["hp"]
            if uid not in actors:
                actors[uid] = dict(
                    uid=uid,
                    name=sig,
                    first=t,
                    until=t,
                    initial_hp=health,
                    initial_cap=a["maxhp"],
                    capacity=a["maxhp"],
                    deaths=[],
                    gain=0.0,
                    credited=0.0,
                    first_damage=None,
                    last_damage=None,
                    observed_hp=health,
                    clips=Counter(),
                    hurt=0.0,
                    shield=0.0,
                    avoid=0,
                )
            rec = actors[uid]
            if a["maxhp"] != rec["capacity"]:
                rec["capacity"] = max(rec["capacity"], a["maxhp"])
            elif health > rec["observed_hp"]:
                rec["gain"] += health - rec["observed_hp"]
            pose[uid] = a
            if uid in active:
                b = active[uid]
                if t - b["until"] == 1 and b["clip"] == clip and b["end_age"] - rate < 0.09:
                    age_diff = rate - b["end_age"]
                    if 0.001 < age_diff < 0.09:
                        clocks[(uid, clip)].append(1 / age_diff)
                else:
                    del active[uid]
            if uid not in active:
                rec["clips"][clip] += 1
                active[uid] = dict(
                    t=t,
                    until=t,
                    uid=uid,
                    name=sig,
                    clip=clip,
                    age=rel(rate),
                    hp=health,
                    x=rel(a["x"]),
                    y=rel(a["y"]),
                    dx=rel(a["dx"]),
                    dy=rel(a["dy"]),
                    face=a["face"],
                    immune=a["immune"],
                    kind=s["enemyAction"][j] if j < len(s["enemyAction"]) else "",
                )
                segments.append(active[uid])
            length = t - active[uid]["t"]
            active[uid].update(
                until=t,
                elapsed=length + 1,
                after=health,
                end_age=rate,
                x1=rel(a["x"]),
                y1=rel(a["y"]),
            )
            rec.update(until=t, observed_hp=health)
            if t == d["t"]:
                hull = s["enemyBoxes"][4 * j : 4 * j + 4]
                path.append(
                    dict(
                        t=t,
                        uid=uid,
                        kind=sig,
                        clip=clip,
                        age=rel(rate),
                        hp=health,
                        cap=a["maxhp"],
                        immune=int(a["immune"]),
                        x=rel(a["x"]),
                        y=rel(a["y"]),
                        box=typed([rel(v) for v in hull]),
                        face=a["face"],
                        dx=rel(a["dx"]),
                        dy=rel(a["dy"]),
                        cmd=d["code"],
                        nav=d["nav"],
                        defense=d.get("defense", ""),
                        target=d.get("slot"),
                        ph=s["hp"],
                        motion=s["motionClip"],
                        dash=int(s["dashReady"]),
                        protected=int(s["evasion"]),
                        orbs=len(s["orbs"]),
                    )
                )
        dedup, dead, errors = adjusted(s, e["state"])
        for uid, hp_loss, left in dedup:
            if uid not in actors:
                continue
            a = pose[uid]
            rec = actors[uid]
            rec["credited"] += hp_loss
            if rec["first_damage"] is None:
                rec["first_damage"] = t + 1
            rec["last_damage"] = t + 1
            output.append(
                dict(
                    t=t + 1,
                    uid=uid,
                    name=a["kind"],
                    clip=a["clip"],
                    amount=hp_loss,
                    left=left,
                    dx=rel(a["dx"]),
                    dy=rel(a["dy"]),
                    pose=s["motionClip"],
                    nav=d["nav"],
                )
            )
        for u in dead:
            if u in actors:
                actors[u]["deaths"].append(t + 1)
        for c in e["ledger"]["contacts"]:
            if not (c["damage"] or c["absorbed"] or c["evaded"]):
                continue
            uid = c["uid"]
            if uid in actors:
                rec = actors[uid]
                rec["hurt"] += c["damage"]
                rec["avoid"] += int(c["evaded"])
                rec["shield"] += c["absorbed"]
            a = pose.get(uid, {})
            m = active.get(uid, {})
            contacts.append(
                dict(
                    t=t + 1,
                    uid=uid,
                    name=a.get("kind", "unknown"),
                    clip=a.get("clip") or "-",
                    seen=t - m.get("until", t),
                    age=rel(a.get("age") or 0),
                    elapsed=t - m.get("t", t),
                    dx=rel(a.get("dx", 0)),
                    dy=rel(a.get("dy", 0)),
                    face=a.get("face"),
                    amount=c["damage"],
                    absorb=c["absorbed"],
                    evade=int(c["evaded"]),
                    source=c["channel"],
                    move=c["move"],
                    shot=c["shot"],
                    cmd=e["key"],
                    nav=d["nav"],
                    defense=d.get("defense"),
                    pose=s["motionClip"],
                    dash=int(s["dashReady"]),
                    evading=int(s["evasion"]),
                    hp=s["hp"],
                    remaining=e["state"]["hp"],
                )
            )
    table = []
    for (u, k), x in clocks.items():
        a = [c for c in contacts if c["uid"] == u and c["clip"] == k]
        clock = round(median(x), 4)
        table.append(
            dict(
                uid=u,
                clip=k,
                n=len(x),
                ticks=clock,
                segments=actors[u]["clips"][k],
                hits=len(a),
                avoided=sum(i["evade"] for i in a),
                loss=sum(i["amount"] for i in a),
                debits=typed([round(clock * v["age"]) for v in a]),
                starts=typed([v["elapsed"] for v in a]),
            )
        )
    for val, tag in [
        (segments, "segments"),
        (table, "rates"),
        (path, "samples"),
        (gains, "player"),
        (output, "out"),
        (contacts, "in"),
    ]:
        if val:
            csvout(root / (tag + ".csv"), val)
    result = dict(
        actors=list(actors.values()),
        actions=action.most_common(50),
        loss=sum(c["amount"] for c in contacts),
        restored=sum(c["healing"] for c in gains),
        total=len(segments),
        confirmed=len(output),
    )
    seal(root / "actors.json", result)
    print(
        n,
        i,
        room,
        z["kind"],
        [
            (
                r["name"],
                r["initial_cap"],
                r["capacity"],
                round(r["observed_hp"]),
                r["deaths"],
                round(r["credited"]),
                round(r["hurt"]),
            )
            for r in actors.values()
            if r["capacity"] >= 300
        ][:7],
    )
    print([(v["clip"], v["ticks"], v["hits"], v["loss"]) for v in table if v["hits"]][:14])


if __name__ == "__main__":
    process(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
