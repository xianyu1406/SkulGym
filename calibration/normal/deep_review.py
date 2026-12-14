"""Pre-drop evidence on recorded descents. Does not extrapolate completion."""

from basech import *
from journey import observed, view
from control_replay import hide
from shaft import Hatch
from terrain import Graph
from arena_lab import read_zone
from types import SimpleNamespace as T
from copy import deepcopy


def measure(label, dest):
    n, i, scene = label.split("/")
    v = runs(n, False)[int(i)]
    f = batch(n) / v["file"]
    assert v["status"] not in ("active", "technical") and sha(f) == v["sha256"]
    z = next(q for q in v["regions"] if q["room"] == int(scene))
    g = Graph()
    a = T(g=g, f=T(last_damage=-400), started=z["start"], options={"deep_exit": True})
    active = Hatch()
    vote = None
    records = []
    confirmed = None
    for step, raw, d, e in read_zone(f, z):
        t = step - 1
        p = view(hide(raw))
        s = observed(p)
        g.trace(p, t)
        if d["t"] == t and d["task"] == "fight":
            g.update(s, t)
            out = active.straight_down(s, t, a)
            if out and not vote:
                vote = out | dict(x=s["footX"], recorded=d["code"], nav=d["nav"])
                actor = next((q for q in entities(s) if q["uid"] == out["lower"]), None)
                assert actor and actor["dy"] < -5.8
                g.current = g.current._replace(kind=1)
                assert not active.straight_down(s, t, a)
                g.current = g.current._replace(kind=2)
                w = g.wall
                g.wall = {}
                assert not active.straight_down(s, t, a)
                g.wall = w
            if vote and not confirmed and s["grounded"] and s["footY"] < vote["y"] - 4.6:
                confirmed = t
        if e["dealt"]:
            a.f.last_damage = step
    print(label, vote, confirmed, flush=True)
    seal(
        dest / (label.replace("/", "-") + ".json"),
        dict(first=vote, natural_landing=confirmed, source=v["sha256"]),
    )


if __name__ == "__main__":
    dest = LOG / "regression" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    seal(dest / "files.json", manifest([Path(__file__), BASE / "shaft.py", BASE / "terrain.py"]))
    for q in sys.argv[2:]:
        measure(q, dest)
