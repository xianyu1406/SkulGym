"""Compare legitimate low passages with a signal for a higher landing.
Test against historical states only, retaining all actions in the immutable logs.
"""

from basech import *
from terrain import Deck, Graph, entities
from clearance import Clearance, upper_step
from arena_lab import read_zone
from control_replay import hide
from journey import view
from types import SimpleNamespace as T
from chapter import guard


def visit(src):
    n, i, r = src.split("/")
    v = runs(n, False)[int(i)]
    p = batch(n) / v["file"]
    assert v["status"] not in ("technical", "active") and sha(p) == v["sha256"]
    zone = next(q for q in v["regions"] if q["room"] == int(r))
    g = Graph()
    proposals = []
    drops = 0
    for step, raw, d, e in read_zone(p, zone):
        t = step - 1
        s = view(hide(raw))
        g.trace(s, t)
        if d["t"] != t:
            continue
        g.update(s, t)
        if d["task"] not in ("explore", "fight", "exit") or not s["grounded"] or d["code"] != 96:
            continue
        drops += 1
        goal = d.get("object") or next((q for q in entities(s) if q["uid"] == d.get("slot")), None)
        if not goal or abs(goal["dx"]) > 15 or not upper_step(g, goal):
            continue
        c = Clearance()
        who = T(motion=T(reset_flight=lambda: None, flight=T(call=None), last_launch=0))
        out = c.maneuver(s, t, d, g, goal, who)
        if not out:
            continue
        guard(out[0])
        proposals.append(
            dict(
                t=t,
                dx=goal["dx"],
                dy=goal["dy"],
                old=d["nav"],
                proposal=out,
                origin=g.current,
                flight=c.flight,
            )
        )
        old = g.nodes
        g.nodes = [g.current]
        assert not upper_step(g, goal)
        g.nodes = old
    return dict(case=src, sha=v["sha256"], drops=drops, altered=proposals)


if __name__ == "__main__":
    path = LOG / "regression" / sys.argv[1]
    path.mkdir(exist_ok=False, parents=True)
    seal(
        path / "files.json", manifest([Path(__file__), BASE / "clearance.py", BASE / "journey.py"])
    )
    for q in sys.argv[2:]:
        v = visit(q)
        seal(path / (q.replace("/", "-") + ".json"), v)
        print(q, v["drops"], [(p["t"], p["proposal"]) for p in v["altered"][:6]], flush=True)
