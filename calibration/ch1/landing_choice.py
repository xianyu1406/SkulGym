"""Recovery proposal for a target standing beside a repeatedly activated spring."""

from terrain import axis, sign, entities
from collections import deque


class SpringLanding:
    def __init__(self):
        self.impulses = deque(maxlen=12)
        self.last_attack = -200
        self.side = None

    def tick(self, b, s, t, event):
        if event["dealt"] or event["deaths"]:
            self.impulses.clear()
            self.side = None
        if s["vy"] >= 18.0 and b["vy"] < 3.0:
            self.impulses.append((t, b["footX"], b["footY"]))

    def guide(self, s, t, d, o, agent):
        if (
            not o
            or d.get("task") != "fight"
            or s["grounded"]
            or s["vy"] > -1
            or o["dy"] > -0.27
            or o["dy"] < -7.7
            or abs(o["dx"]) > 4.1
            or s["motionClip"] in ("Dash", "Skill")
        ):
            return
        if len(self.impulses) < 2:
            return
        recent = [
            p
            for p in self.impulses
            if t - p[0] <= 396 and abs(p[1] - o["x"]) < 3 and abs(p[2] - o["y"]) < 1.04
        ]
        if len(recent) < 2:
            return
        x = s["footX"]
        y = s["footY"]
        g = agent.g
        landing = g.find(o["x"], o["y"], 0.46, 0.56)
        if not landing or landing.kind != 2:
            return
        pad = next(
            (
                p
                for p in g.nodes
                if p.kind == 4 and p.dx(o["x"]) < 1.3 and abs(p.y - landing.y) < 1.12
            ),
            None,
        )
        if not pad:
            return
        viable = []
        for side in (-1, 1):
            aim = pad.edge(side) + side * 0.76
            if not landing.inside(aim, -0.24):
                continue
            bias = 0.55 if self.side and side != self.side else 0.0
            cost = g.price(aim, landing.y, t) + abs(aim - x) * 0.38 + abs(o["x"] - aim) + bias
            viable.append((cost, side, aim))
        if not viable:
            return
        cost, k, aim = min(viable)
        self.side = k
        d["alternate_pad"] = dict(
            repeats=len(recent), offset=round(aim - x, 3), landing=landing, pad=pad
        )
        if (
            abs(o["dx"]) < 1.47
            and -0.15 < o["dx"] * s["facing"]
            and 0.75 <= -o["dy"] < 2.17
            and s["vy"] < -5.8
            and not s["motionClip"]
            and t - self.last_attack > 27
        ):
            self.last_attack = t
            return 9 + axis(o["dx"], 0.14), "strike_above_spring"
        return axis(aim - x, 0.105), "land_beside_spring"
