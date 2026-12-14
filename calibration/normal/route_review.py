"""Evaluate only contemporaneous alternatives. Never claim altered outcomes."""

from basech import *
from collections import Counter
from copy import deepcopy
from types import SimpleNamespace as T
from arena_lab import read_zone
from barrier_routes import alternate_level, faces, sealed_direction, via_opening
from landing_choice import SpringLanding
from journey import observed, view
from control_replay import hide
from terrain import Graph
from chapter import guard
from rim import Rim


def evaluate(n, i, room):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert v["status"] not in ("active", "technical") and v["sha256"] == sha(f)
    z = next(x for x in v["regions"] if x["room"] == room)
    g = Graph()
    m = SpringLanding()
    a = T(
        g=g,
        spring=m,
        defer={},
        motion=T(flight=T(call=None), reset_flight=lambda: None),
        started=z["start"],
        f=T(last_damage=-999),
        options=dict(step_spring=True),
    )
    count = Counter()
    first = {}

    def save(label, t, d, **fields):
        count[label] += 1
        if label not in first:
            first[label] = dict(
                t=t, was=d.get("slot"), command=d.get("code"), nav=d.get("nav"), **fields
            )

    for step, raw, d, e in read_zone(f, z):
        s = observed(view(hide(raw)))
        t = step - 1
        g.trace(view(hide(raw)), t)
        if d["t"] == t:
            g.update(s, t)
            roster = {q["uid"]: q for q in entities(s)}
            rows = deepcopy(d.get("candidates") or [])
            if (
                d.get("task") == "fight"
                and d.get("slot") in roster
                and rows
                and all(r["uid"] in roster for r in rows)
            ):
                pool = [roster[r["uid"]] for r in rows]
                pick = next((j for j, row in enumerate(rows) if row["uid"] == d["slot"]), None)
                if pick is not None:
                    count["fight"] += 1
                    new, choices = alternate_level(a, s, t, pool, (pick, rows))
                    q = pool[pick]
                    best = pool[new]
                    if pick != new:
                        access = choices[new]["access"]
                        save(
                            access["reason"],
                            t,
                            d,
                            next=best["uid"],
                            target_y=best["y"],
                            previous_y=q["y"],
                            access=access,
                        )
                    detour = via_opening(a, s, t, q)
                    if detour:
                        save("via", t, d, intermediate=detour)
                    if s["grounded"] and q["dy"] < -4.8:
                        old = Rim(False)
                        candidate = Rim(True)
                        for obj in (old, candidate):
                            obj.inspect(s, g, t, q["dx"], q["dy"])
                        if old.pending != candidate.pending:
                            save(
                                "rim",
                                t,
                                d,
                                prior=old.pending,
                                option=candidate.pending,
                                walls=list(faces(g)),
                                height=q["y"],
                            )
                    if (
                        new != pick
                        and choices[new]["access"]["reason"] == "relay"
                        and "key" not in first
                    ):
                        action = m.relay(s, t, d.copy(), best, a)
                        if action:
                            guard(action[0])
                            save("key", t, d, alternative=action, choice=best["uid"], relay=m.route)
                            m.route = None
        m.tick(s, observed(view(hide(e["state"]))), step, e)
        if e.get("dealt"):
            a.f.last_damage = step
    print(n, i, room, count, {k: row["t"] for k, row in first.items()}, flush=True)
    return dict(raw=v["sha256"], counts=count, first=first)


if __name__ == "__main__":
    dest = LOG / "regression" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    seal(
        dest / "files.json",
        manifest(
            [
                BASE / file
                for file in (
                    "barrier_routes.py",
                    "rim.py",
                    "journey.py",
                    "landing_choice.py",
                    "route_review.py",
                )
            ]
        ),
    )
    for q in sys.argv[2:]:
        n, i, k = q.split("/")
        seal(dest / (q.replace("/", "-") + ".json"), evaluate(n, int(i), int(k)))
