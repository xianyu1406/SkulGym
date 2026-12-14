"""Replay motion proposals on previously captured special-room observations.
Any shifted decision beyond the first is a teacher-forced diagnostic, not a
new observation or a claim of subsequent success.
"""

from basech import *
from inspectch import sample
from journey import view
from terrain import Graph
from steer import Motion
from ascent import Ascent
from types import SimpleNamespace


def audit(n, i, factory=Ascent):
    r = runs(n)[i]
    labels = {q["room"]: q for q in r.get("regions", []) if q["kind"] == "special"}
    rows = []
    old = None
    for t, s, d, e in sample(n, i, None):
        label = labels.get(s["room"])
        if label is None or label["start"] > t or e["transition"] or not s["playerId"]:
            continue
        if old != s["room"]:
            g = Graph()
            actor = SimpleNamespace(g=g, motion=Motion(g, "probe"))
            checker = factory()
            old = s["room"]
            record = dict(
                name=n,
                id=i,
                room=old,
                kind=label["kind"],
                layout=label["map"],
                duration=label["duration"],
                cleared=bool(label.get("exit")),
                proposed=0,
                changed=0,
                first=None,
                first_choice=None,
                first_dx=None,
                first_dy=None,
                next_lip=None,
                ascents=0,
                highest=round(s["footY"], 3),
            )
            rows.append(record)
        g.trace(s, t)
        if t != d.get("t"):
            continue
        g.update(s, t)
        if s["grounded"]:
            record["highest"] = max(record["highest"], round(s["footY"], 3))
        if not d.get("object"):
            continue
        g.search(s["footX"], t)
        opt = checker.guide(view(s), t, d, actor, d["object"])
        if not opt:
            continue
        record["proposed"] += 1
        if d["code"] != opt[0]:
            record["changed"] += 1
            if record["first"] is None:
                record.update(
                    first=t,
                    first_choice=[d["nav"], d["code"], opt[1], opt[0]],
                    first_dx=round(d["object"]["dx"], 3),
                    first_dy=round(d["object"]["dy"], 3),
                )
        if opt[1] == "ascend_step":
            record["ascents"] += 1
            if record["next_lip"] is None:
                record["next_lip"] = round(checker.flight["y"] - s["footY"], 2)
    return rows


def review(tag, names):
    home = LOG / "vertical" / tag
    home.mkdir(parents=True, exist_ok=False)
    seal(
        home / "plan.json",
        dict(
            names=names,
            files=manifest(
                [BASE / "ascent.py", BASE / "vertical_review.py"]
                + [batch(n) / "session.json" for n in names]
            ),
        ),
    )
    records = []
    for n in names:
        for t in runs(n):
            if not any(z["kind"] == "special" for z in t.get("regions", [])):
                continue
            observations = audit(n, t["id"])
            records += observations
            print(
                n,
                t["id"],
                [
                    (
                        v["layout"],
                        v["duration"],
                        v["first"],
                        v["first_choice"],
                        v["first_dx"],
                        v["first_dy"],
                    )
                    for v in observations
                ],
                flush=True,
            )
        if records:
            csvout(home / "observations.csv", records)


if __name__ == "__main__":
    review(sys.argv[1], sys.argv[2:])
