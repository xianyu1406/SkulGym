"""Offline measurements. Labels are future receipts; a feature row uses only prior observations.
Intentionally not imported by the online agent."""

from basech import *
from inspectch import sample
from overhead import features
from collections import deque
from statistics import median


def extract(n, i, r):
    active = deque()
    sub = []
    matched = []
    bound = {}
    for t, s, d, e in sample(n, i, None):
        if e["transition"] or s["blocked"]:
            active.clear()
            bound.clear()
            continue
        if d.get("task") not in ("fight", "explore", "reward", "exit", "gear"):
            active.clear()
            continue
        bound.update(dict(zip(s["enemyIds"], s["enemyNames"])))
        if t == d["t"] and not s["grounded"] and s["motionClip"] != "Dash":
            if max([0] + [a["maxhp"] for a in entities(s)]) < 340:
                z = features(s, d) | dict(
                    name=n,
                    id=i,
                    room=s["room"],
                    layout=s["map"],
                    t=t,
                    ready=int(s["dashReady"]),
                    jump=int(not s["airJumpCount"]),
                    motion=s["motionClip"],
                    nav=d["nav"],
                    code=d["code"],
                    loss=0,
                    anonymous=0,
                    head=0,
                    ground=0,
                    contact=0,
                    evaded=0,
                )
                sub.append(z)
                active.append(z)
        while active and active[0]["t"] < t - 9:
            active.popleft()
        for p in e["ledger"]["contacts"]:
            if not p["damage"] and not p["evaded"] and not p["absorbed"]:
                continue
            terrain = (
                p["channel"] == "Ranged" and p["move"] == p["shot"] == 0 and p["uid"] not in bound
            )
            high = (
                terrain
                and 0.97 < p["event_y"] - s["footY"] < 2.24
                and not s["grounded"]
                and s["vy"] >= -4.5
            )
            low = terrain and -1.77 < p["event_y"] - s["footY"] < 0.3 and s["vy"] < -3.3
            if terrain:
                matched.append(
                    dict(
                        name=n,
                        id=i,
                        room=s["room"],
                        layout=s["map"],
                        t=t,
                        dmg=p["damage"],
                        evaded=p["evaded"],
                        relative_y=round(p["event_y"] - s["footY"], 3),
                        high=high,
                        low=low,
                        unassigned=not (high or low),
                        head_pre=any(z["ceiling"] for z in active),
                        fall_pre=any(z["floor"] for z in active),
                        can_dash=any(z["ready"] for z in active),
                        can_jump=any(z["jump"] for z in active),
                        pre=len(active),
                        **features(s, d),
                    )
                )
            for z in active:
                z["contact"] += 1
                z["evaded"] += int(p["evaded"])
                z["loss"] += p["damage"]
                z["anonymous"] += p["damage"] * terrain
                z["head"] += p["damage"] * high
                z["ground"] += p["damage"] * low
    return sub, matched


def collect(tag, names):
    dest = LOG / "air" / tag
    dest.mkdir(parents=True, exist_ok=True)
    groups = []
    for name in names:
        tasks = runs(name)
        groups.extend(
            (name, r["id"]) for r in tasks if r.get("status") not in ("map_mismatch", "technical")
        )
    specs = dict(
        ids=groups,
        files=manifest([BASE / "air_data.py", BASE / "overhead.py"]),
        data=manifest([batch(name) / "session.json" for name in names]),
        annotations="Unbound contact only; not evidence of actor ownership or a guaranteed avoidance.",
    )
    reg = dest / "spec.json"
    if not reg.exists():
        seal(reg, specs)
    assert read(reg) == json.loads(json.dumps(specs))
    for name in names:
        if (dest / (name + "-totals.json")).exists():
            continue
        rows = []
        events = []
        for n, i in groups:
            if name == n:
                a, b = extract(n, i, None)
                rows.extend(a)
                events.extend(b)
        if rows:
            csvout(dest / (name + "-windows.csv"), rows)
        if events:
            csvout(dest / (name + "-events.csv"), events)
        summary = dict(air=len(rows), events=len(events))
        for key, lead, alert in [("head", "head_pre", "ceiling"), ("ground", "fall_pre", "floor")]:
            test = [e for e in events if e["high" if key == "head" else "low"] and e["dmg"]]
            summary[key] = dict(
                n=len(test),
                hp=sum(x["dmg"] for x in test),
                warned=sum(x[lead] for x in test),
                legal=sum(bool(x[lead] and x["can_dash"]) for x in test),
                alarms=sum(x[alert] for x in rows),
                tp=sum(x[alert] and x[key] > 0 for x in rows),
            )
        print(name, summary, flush=True)
        seal(dest / (name + "-totals.json"), summary)


if __name__ == "__main__":
    collect(sys.argv[1], sys.argv[2:])
