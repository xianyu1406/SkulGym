"""Optional, unpromoted controller for the next transfer study.
Attack phases are estimated from recorded health and animation events only.
A proximity-linked hazard is deliberately not treated as an attributed hit.
"""

from basech import *
from terrain import sign, side
from collections import defaultdict


def library():
    d = LOG / "threats/pass01"
    support = csvread(d / "phases.csv")
    result = defaultdict(list)
    for q in support:
        if int(q["n"]) < 4:
            continue
        key = q["kind"] + "/" + q["clip"]
        result[key].append(
            dict(
                rate=int(q["period"]),
                first=int(q["t0"]),
                last=int(q["t1"]),
                n=int(q["n"]),
                radius=min(3.3, float(q["dx"]) + 0.45),
                height=min(2.45, float(q["dy"]) + 0.72),
                cost=min(13, max(2, float(q["loss"]) / max(1, int(q["n"]) - int(q["evaded"])))),
                positional=bool(int(q["spatial"])),
            )
        )
    return dict(result)


def predictions(s, prior):
    rows = []
    for a in entities(s):
        if not a["clip"] or not a["age"]:
            continue
        for h in prior.get(a["kind"] + "/" + a["clip"], ()):
            phase = round(a["age"] * h["rate"])
            earliest = h["first"] - phase
            latest = h["last"] - phase
            if latest < 0 or earliest > 28:
                continue
            t = max(0, earliest)
            dx = a["dx"] + (a["vx"] - s["vx"]) * min(9, t) / 60
            dy = a["dy"] + (a["vy"] - s["vy"]) * min(5, t) / 60
            if min(abs(a["dx"]), abs(dx)) > h["radius"] or min(abs(a["dy"]), abs(dy)) > h["height"]:
                continue
            if not h["positional"] and -dx * a["face"] < -0.74 and abs(dx) > 1.05:
                continue
            rows.append(
                dict(
                    actor=a["uid"],
                    kind=a["kind"],
                    eta=t,
                    until=latest,
                    dx=round(dx, 2),
                    dy=round(dy, 2),
                    statistical=h["positional"],
                    loss=h["cost"],
                )
            )
    return sorted(rows, key=lambda q: (q["eta"], -q["loss"]))


class Buffer:
    def __init__(self, spec):
        self.spec = spec
        self.ends = 0
        self.dash = -1000
        self.reason = None
        self.alert = []
        self.planned = False

    def safe(self, s, g, d, t):
        x = s["footX"]
        y = s["footY"]
        if not s["grounded"] or g.current is None:
            return False
        travel = min(2.51, max(0, s["rays"][side(d)] - 0.31))
        if travel < 0.60 or not g.current.inside(x + d * travel, -0.16):
            return False
        if any(
            n.kind == 4 and n.dx(x + d * travel) < 0.36 and abs(n.y - y) < 0.76 for n in g.nodes
        ):
            return False
        return g.price(x + d * travel, y, t) < 1.2

    def tick(self, t, dash):
        if dash:
            self.dash = t - 1

    def pick(self, s, t, plan, legacy, agent):
        key, why, eta, impact = legacy
        g = agent.g
        self.alert = predictions(s, self.spec)
        self.planned = False
        if not self.alert and t >= self.ends:
            return legacy
        if s["blocked"] or plan["task"] in ("transition", "dialogue", "supply"):
            return legacy
        if t < self.ends and t - self.dash < 13 and s["motionClip"] == "Dash" and key >= 3:
            return 0, "complete_evasion", eta, True
        if not self.alert or s["motionClip"] == "Dash" or (not s["grounded"] and agent.motion.leg):
            return legacy
        event = self.alert[0]
        delay = event["eta"]
        if (
            7 < delay <= 24
            and key in (6, 7, 8)
            and why not in ("evade", "hold", "reverse_guard")
            and not impact
        ):
            return key % 3, "conserve", eta, impact
        if delay > 6 or not s["dashReady"] or plan["task"] != "fight" or eta > 0 and eta <= 6:
            return legacy
        prospects = []
        for d in (-1, 1):
            if not self.safe(s, g, d, t):
                continue
            dist = min(2.5, s["rays"][side(d)] - 0.31)
            cost = 0.17 * (d != s["facing"])
            for h in self.alert:
                if h["eta"] >= 10 and h["eta"] < 28 and abs(h["dx"] - dist * d) < 1.6:
                    cost += h["loss"]
            if self.alert:
                cost += min(5, abs(event["dx"] - d * dist)) * 0.22
            prospects.append((cost, d))
        if not prospects:
            return legacy
        self.planned = True
        self.ends = t + min(13, max(6, event["until"] + 2))
        direction = min(prospects)[1]
        return (8 if direction > 0 else 7), "animation_guard", eta, True


def fit(name):
    folder = LOG / "threats/pass01"
    protocol = read(folder / "protocol.json")
    assert not any(k.startswith("gate") for k in protocol["fit"])
    seal(
        CONF / name,
        dict(
            source=sha(folder / "phases.csv"),
            fit=protocol["fit"],
            held=protocol["test"],
            profiles=library(),
            note="Exploratory timing, spatial_only events are not attributed. No changes to metrics or historical controller.",
        ),
    )


if __name__ == "__main__":
    fit(sys.argv[1])
