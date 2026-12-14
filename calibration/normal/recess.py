"""A shallow ledge below a ceiling can launch a diagonal jump into open air.
This transition is missed by a purely vertical headroom test. Use feedback
until touchdown, and temporarily reject the same exit after two misses."""

from terrain import axis, side, entities


class Recess:
    def __init__(self):
        self.step = None
        self.refused = {}
        self.tried = {}
        self.last = -999

    def options(self, s, t, g, o):
        x, y = s["footX"], s["footY"]
        p = g.current
        if not p or p.kind != 1 or p.span() < 1.0 or p.span() > 7.8 or o["dy"] < 1.53:
            return
        for k in (-1, 1):
            lip = p.edge(k)
            if abs(lip - x) > 5.5 or s["rays"][side(k)] < abs(lip - x) + 0.55:
                continue
            if not any(
                q.kind == 1 and q.y < p.y - 0.68 and q.inside(lip + k * 0.6, 0.15) for q in g.nodes
            ):
                continue
            head = g.headroom(lip - k * 0.53, p.y)
            if not 1.85 < head < 5.45:
                continue
            if g.headroom(lip + k * 0.97, p.y) < head + 1.27:
                continue
            for m in g.nodes:
                if m.kind != 2 or not 1.7 < m.y - p.y < 4.45:
                    continue
                aim = m.secure(lip, 0.79)
                gap = (aim - lip) * k
                if not 1.06 < gap < 5.27 or m.y > o["y"] + 1.4:
                    continue
                if (
                    head >= m.y - p.y + 0.7
                    or g.price(aim, m.y, t) > 1.75
                    or g.headroom(aim, p.y) < m.y - p.y + 0.91
                ):
                    continue
                if o["dx"] * k < 0 and (
                    o["dy"] < 4.85 or s["rays"][side(-k)] > abs(p.edge(-k) - x) + 0.35
                ):
                    continue
                key = (round(lip * 2), round(y * 2), round(m.y * 2), k)
                if self.refused.get(key, 0) > t:
                    continue
                yield (
                    m.dx(o["x"]) + 2.7 * abs(o["y"] - m.y) + abs(aim - x),
                    dict(
                        way=k,
                        lip=lip,
                        aim=aim,
                        height=m.y,
                        origin=y,
                        ts=t,
                        jump=None,
                        boost=None,
                        key=key,
                    ),
                )

    def act(self, s, t, o, d, agent):
        if (
            not o
            or d["task"] not in ("explore", "fight", "exit", "reward")
            or s["blocked"]
            or o.get("popup")
        ):
            self.step = None
            return
        x, y = s["footX"], s["footY"]
        if any(q["hp"] >= 1 and abs(q["dx"]) < 2.49 and abs(q["dy"]) < 1.22 for q in entities(s)):
            self.step = None
            return
        if not self.step and s["grounded"] and t - self.last > 18:
            choice = min(self.options(s, t, agent.g, o), key=lambda v: v[0], default=None)
            if choice:
                self.step = choice[1]
        r = self.step
        if not r:
            return
        k = r["way"]
        tag = r["key"]
        if (
            t - r["ts"] > 183
            or y < r["origin"] - 0.54
            or r["jump"] is not None
            and s["grounded"]
            and t - r["jump"] > 9
        ):
            if abs(y - r["height"]) > 0.45:
                self.tried[tag] = self.tried.get(tag, 0) + 1
                self.refused[tag] = t + (400 if self.tried[tag] >= 2 else 45)
            else:
                self.tried.pop(tag, None)
            self.step = None
            self.last = t
            return
        d["return_ledge"] = dict(r)
        if r["jump"] is None:
            if not s["grounded"]:
                self.step = None
                return
            off = (r["lip"] - x) * k
            if off > 0.644:
                return axis(k), "walk_to_opening"
            if off < 0.18 or s["motionClip"]:
                return (axis(-k) if off < 0.18 else 0), "balance_at_lip"
            r["jump"] = t
            agent.motion.reset_flight()
            agent.g.pending = None
            agent.motion.last_launch = t
            return 3 + axis(k), "rise_outward"
        steer = axis(r["aim"] - x, 0.14)
        if (
            not s["grounded"]
            and s["airJumpCount"] == 0
            and t - r["jump"] >= 9
            and s["vy"] <= 3.7
            and s["rays"][4] > 1.44
            and not r["boost"]
            and y < r["height"] + 0.23
        ):
            r["boost"] = t
            return 3 + steer, "rise_after_ceiling"
        return steer, "settle_on_ledge"
