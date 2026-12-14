"""Causal navigation replay on old failure streams. A changed action is not a live reward."""

from basech import *
from journey import view, Whole
from terrain import Graph
from frontier import Survey
from landing_choice import SpringLanding
from inspectch import sample
from types import SimpleNamespace

REFERENCE = ROOT / "reports-ch1/runs"
PROBES = [("final02", 2), ("final02", 6), ("final02", 7), ("chap17", 0), ("chap17", 3)]


def recall(n, i):
    q = read(REFERENCE / n / "session.json")["trials"][i]
    start = q["regions"][-1]["start"]
    g = Graph()
    agent = SimpleNamespace(g=g)
    test = Survey()
    spring = SpringLanding()
    rows = []
    seen = Counter()
    for t, raw, d, e in sample(n, i, REFERENCE):
        if t < start or e["transition"]:
            continue
        s = view(raw)
        g.trace(s, t)
        if t == d["t"]:
            g.update(s, t)
            obj = d.get("object") or next(
                (v for v in entities(s) if v["uid"] == d.get("slot")), None
            )
            if obj and d.get("task") in ("fight", "explore"):
                if s["grounded"]:
                    well = g.search(s["footX"], t)
                    plan = test.select(s, t, obj, well, agent)
                    call = None
                    if plan:
                        z = plan[0]
                        desired = (
                            z.depart
                            if z.mode == "rise" and abs(z.depart - s["footX"]) > 0.5
                            else z.target
                        )
                        call = (test.last_goal, desired, z.dst.y)
                else:
                    p = spring.guide(s, t, d, obj, agent)
                    call = (
                        (p[1], s["footX"] + d["alternate_pad"]["offset"], obj["y"]) if p else None
                    )
                if call:
                    seen[call[0]] += 1
                    if seen[call[0]] < 7:
                        rows.append(
                            dict(
                                name=n,
                                id=i,
                                t=t,
                                x=s["footX"],
                                y=s["footY"],
                                nav=d["nav"],
                                command=d["code"],
                                case=call[0],
                                aim=call[1],
                                aim_y=call[2],
                                dx=obj["dx"],
                                dy=obj["dy"],
                            )
                        )
        test.receipt(s, view(e["state"]), t + 1, e)
        spring.tick(s, view(e["state"]), t + 1, e)
    return rows, dict(seen)


if __name__ == "__main__":
    home = LOG / "recovery" / sys.argv[1]
    home.mkdir(parents=True, exist_ok=False)
    cases = []
    events = []
    for n, i in PROBES:
        r, stats = recall(n, i)
        print(n, i, stats, flush=True)
        cases.extend(r)
        events.append(dict(name=n, i=i, alerts=stats))
    csvout(home / "options.csv", cases)
    seal(
        home / "results.json",
        dict(
            counts=events,
            code=manifest([BASE / "frontier.py", BASE / "landing_choice.py", Path(__file__)]),
        ),
    )
