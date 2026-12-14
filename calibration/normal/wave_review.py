"""Replay ascending projectile contacts against contemporaneous observations.
A proposal is not a real dodge. No action from these logs is sent to the client.
"""

from basech import *
from arena_lab import read_zone
from journey import observed, view
from ch1_stride import Continuity
from control_replay import hide
from terrain import Graph
from chapter import guard
from types import SimpleNamespace as T
from collections import Counter, deque
from orbital import PersistentShot


def evaluate(arg, out, method):
    n, i, room = arg.split("/")
    v = runs(n, False)[int(i)]
    f = batch(n) / v["file"]
    assert v["status"] not in ("active", "technical") and sha(f) == v["sha256"]
    z = next(q for q in v["regions"] if q["room"] == int(room))
    cases = []
    volume = "--volume" in sys.argv
    prefix = "GoldmaneLowClassWizardBigProjectile" if volume else "FlameFlower"
    report = "volume_escape" if volume else "jet"
    a = T(stride=Continuity(), g=Graph(), orbital=PersistentShot(), seen=set())
    votes = deque(maxlen=32)
    types = Counter()
    count = 0
    seen = {}
    extras = []
    for step, raw, d, e in read_zone(f, z):
        t = step - 1
        full = view(hide(raw))
        s = observed(full)
        a.g.trace(full, t)
        a.seen.update(s["enemyIds"])
        row = {p["id"]: p for p in s["orbs"] if p["name"].startswith(prefix)}
        for u, p in row.items():
            if u not in seen:
                seen[u] = t
        if d["t"] == t:
            a.g.update(s, t)
            if d["task"] in ("fight", "explore", "exit", "wave"):
                proposal = None
                trace = None
                if row:
                    count += 1
                    if method:
                        plan = {
                            k: v for k, v in d.items() if k not in (report, "seed", "room", "map")
                        }
                        prior = (
                            d["code"],
                            d.get("defense", "none"),
                            d.get("eta", 0),
                            d.get("impact", False),
                        )
                        candidate = method(s, t, plan, a, prior)
                        if candidate and candidate[0] != prior[0]:
                            proposal = candidate[1]
                            guard(candidate[0])
                            types[proposal] += 1
                            trace = plan.get(report)
                            extras.append(
                                dict(t=t, old=d["code"], proposal=candidate, assessment=trace)
                            )
                    votes.append(
                        (
                            t,
                            set(row),
                            proposal,
                            s["dashReady"],
                            a.stride.protected,
                            t - a.stride.used,
                            trace,
                        )
                    )
        for h in e["ledger"]["contacts"]:
            key = h["shot"]
            if key not in row:
                continue
            p = row[key]
            strikes = [
                (step - b, alt, eta)
                for b, ids, alt, ready, immune, age, eta in votes
                if alt
                and key in ids
                and step - b <= 14
                and (not eta or key in eta.get("hazards", []))
            ]
            ready = [
                step - b
                for b, ids, alt, ready, immune, age, eta in votes
                if key in ids and ready and (not immune or age >= 9) and step - b <= 12
            ]
            cases.append(
                dict(
                    t=step,
                    shot=key,
                    hp=h["damage"],
                    barrier=h["absorbed"],
                    evade=int(h["evaded"]),
                    first=step - seen[key],
                    change=len(strikes),
                    earliest=max((q[0] for q in strikes), default=0),
                    dash_open=len(ready),
                    dash_age=t - a.stride.used,
                    dash=int(s["dashReady"]),
                    in_air=int(not s["grounded"]),
                    prior=d.get("defense"),
                    nav=d.get("nav"),
                    motion=s["motionClip"],
                    dx=round(p["x"] - s["footX"], 3),
                    dy=round(p["y"] - s["footY"] - 0.45, 3),
                    vx=round(s["vx"], 2),
                    vy=round(s["vy"], 2),
                    k=d["code"],
                )
            )
        a.stride.receipt(view(hide(e["state"])), step, e)
        a.orbital.tick(view(hide(e["state"])), step, e)
    key = arg.replace("/", "-")
    if cases:
        csvout(out / (key + ".csv"), cases)
    seal(
        out / (key + ".json"),
        dict(sha256=v["sha256"], substitutions=extras, all=count, arcs=len(seen)),
    )
    for hit in (1, 0):
        sub = [q for q in cases if bool(q["hp"] or q["barrier"]) == bool(hit)]
        print(
            key,
            hit,
            len(sub),
            round(sum(q["hp"] for q in sub), 1),
            "ready",
            sum(bool(q["dash_open"]) for q in sub),
            "early",
            sum(q["first"] >= 4 for q in sub),
            "prior",
            sum(bool(q["change"]) for q in sub),
            count,
            types,
            flush=True,
        )


if __name__ == "__main__":
    if "--volume" in sys.argv:
        from slow_field import assess
    elif "--alarm" in sys.argv:
        from jet_filter import assess
    else:
        assess = None
    out = LOG / "regression" / sys.argv[1]
    out.mkdir(exist_ok=False, parents=True)
    opts = ["wave_review.py", "ripples.py", "mechanisms.py", "disc_path.py"] + (
        ["jet_filter.py"] if assess else []
    )
    if "--volume" in sys.argv:
        opts.extend(["orbital.py", "slow_field.py"])
    seal(out / "files.json", manifest([BASE / q for q in opts]))
    for arg in sys.argv[2:]:
        if not arg.startswith("--"):
            evaluate(arg, out, assess)
