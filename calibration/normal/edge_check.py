"""Detect no-progress exploration and record only the first proposed change."""

from basech import *
from control_replay import hide
from journey import view, observed
from terrain import Graph
from types import SimpleNamespace as T
from descent import Descent
from chapter import guard
import gzip, json, sys


def run(n, i, tag):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert v["status"] == "combat_timeout" and sha(f) == v["sha256"]
    a = T(g=Graph(), motion=T(reset_flight=lambda: None, flight=T(call=None)), f=T(last_damage=-50))
    descent = Descent()
    t = 0
    s = None
    start = v["regions"][-1]["start"]
    with gzip.open(f, "rb") as stream:
        for line in stream:
            if line.startswith(b'{"kind":"frame"'):
                t += 1
                if t < start:
                    continue
                e = json.loads(line)
                s = view(hide(e["state"]))
                a.g.trace(s, t)
                if e.get("dealt"):
                    a.f.last_damage = t
            elif s and line.startswith(b'{"kind":"decision"'):
                d = json.loads(line)
                a.g.update(s, t)
                q = descent.survey(observed(s), t, d, d.get("object"), a)
                if q and q[0] != d["code"]:
                    guard(q[0])
                    result = dict(
                        first=t,
                        was=[d["code"], d["nav"]],
                        candidate=list(q),
                        raw=v["sha256"],
                        prior=descent.direction_log,
                        view=descent.probe,
                        method=sha(BASE / "descent.py"),
                    )
                    path = LOG / "regression" / tag
                    path.mkdir(exist_ok=False, parents=True)
                    seal(path / "edge.json", result)
                    print(typed(result))
                    return
    raise AssertionError("no new input on the recorded prefix")


if __name__ == "__main__":
    run(sys.argv[1], int(sys.argv[2]), sys.argv[3])
