"""Connect a measured stepping stone to the top of a distant face.
A suspected top is provisional until the actor actually lands. No external
level catalogue or state-dependent override of world physics."""

from terrain import axis, side, sign, entities


class Clearance:
    def __init__(self):
        self.flight = None
        self.failed = {}
        self.plan = None
        self.aimed = None

    def estimate(self, s, t, g, o):
        p = g.current
        x, y = s["footX"], s["footY"]
        if not p or not s["grounded"] or p.kind == 4 or o["dy"] < 2.4:
            return
        if p.kind != 2 and o["dy"] < 4.72:
            return
        if abs(o["dx"]) > 15 and not (
            p.kind == 2 and p.span() <= 3.95 and o["dy"] > 3.2 and s["rays"][4] > 3.56
        ):
            return
        k = sign(o["dx"])
        edge = p.edge(k)
        available = (edge - x) * k
        if available < -0.28 or available > 4.7:
            return
        if s["rays"][4] < 2.85 and available < 0.87:
            return
        options = []
        for col, grid in g.wall.items():
            face = col / 10
            span = (face - edge) * k
            if not 1.05 < span < 6.15 or (o["x"] - face) * k < -1.12:
                continue
            if s["rays"][side(k)] < abs(face - x) - 0.72:
                continue
            limits = sorted(h / 10 for h in grid if y - 0.75 < h / 10 < y + 6.0)
            if len(limits) < 4 or limits[0] > y + 1.83:
                continue
            low = top = limits[0]
            for u in limits[1:]:
                if u - top > 1.0:
                    break
                top = u
            if not 1.35 < top - y < 4.39 or top - low < 0.58 or top > o["y"] + 0.48:
                continue
            if any(
                v.y - y > 4.75 and v.kind == 1 and v.inside(face + 0.3 * k, 0.08) for v in g.nodes
            ):
                continue
            if low - y > 0.30 and not any(
                abs(level / 10 - low) < 0.34 and any(0.04 < (v / 10 - face) * k < 1.4 for v in bins)
                for level, bins in g.roof.items()
            ):
                continue
            if span > 4.3 and not s["dashReady"]:
                continue
            launch = p.secure(edge, 0.42)
            if g.headroom(launch, y) < 2.85:
                continue
            key = (col, round(y * 2), k)
            if t < self.failed.get(key, -1):
                continue
            stop = face + 0.64 * k
            floor = top + 0.025
            options.append(
                (
                    abs(o["x"] - stop) + abs(o["y"] - floor) + 0.18 * span,
                    dict(
                        edge=face,
                        k=k,
                        span=span,
                        level=floor,
                        aim=stop,
                        launch=launch,
                        tag=key,
                        at=t,
                        base=y,
                        leap=0,
                    ),
                )
            )
        return min(options, key=lambda z: z[0])[1] if options else None

    def maneuver(self, s, t, d, g, o, a):
        if d["task"] not in ("exit", "explore", "fight") or not o or s["blocked"] or o.get("popup"):
            self.flight = None
            return
        x, y = s["footX"], s["footY"]
        if d["task"] == "fight" and any(
            q["hp"] >= 1 and abs(q["dx"]) < 3.2 and abs(q["dy"]) < 1.27 for q in entities(s)
        ):
            self.flight = None
            return
        if self.flight is None:
            if not s["grounded"]:
                return
            pick = self.estimate(s, t, g, o)
            if pick is None:
                return
            self.flight = pick
        p = self.flight
        k = p["k"]
        dx = p["aim"] - x
        h = p["level"] - y
        if (
            t - p["at"] > 142
            or y < p["base"] - 0.65
            or s["vy"] > 16
            or (p["leap"] and s["grounded"] and t - p["leap"] > 9)
        ):
            if h > 0.57:
                self.failed[p["tag"]] = t + 185
            self.flight = None
            return
        if s["grounded"]:
            if s["motionClip"]:
                return 0, "ready_to_cross"
            pre = p["launch"] - x
            if abs(pre) > 0.22 and not p["leap"]:
                return axis(pre, 0.08), "takeoff_edge"
            p["leap"] = t
            a.motion.reset_flight()
            g.pending = None
            a.motion.flight.call = None
            a.motion.last_launch = t
            return 3 + axis(k), "rise_toward_lip"
        if not p["leap"]:
            self.flight = None
            return
        if s["motionClip"] == "Dash":
            return axis(dx, 0.12), "settle_across"
        if (
            s["airJumpCount"] == 0
            and t - p["leap"] >= 12
            and s["vy"] <= 3.55
            and s["rays"][4] > 1.47
            and (h > 0.05 or abs(dx) > 2.85)
        ):
            return 3 + axis(dx, 0.14), "complete_rise"
        if (
            abs(dx) > 2.23
            and h < -0.26
            and s["dashReady"]
            and s["facing"] == sign(dx)
            and s["vy"] < 3.9
            and s["rays"][side(sign(dx))] > 2.52
            and t - a.motion.flight.last > 19
        ):
            return 6 + axis(dx), "clear_last_gap"
        return axis(dx, 0.12), "reach_beyond_lip"


def on_long_ledge(s, t, g, o):
    if not s["grounded"] or not g.current or g.current.kind != 1:
        return
    x, y = s["footX"], s["footY"]
    dx = o["dx"]
    dy = o["dy"]
    k = sign(dx)
    if abs(dx) < 6.2 or dy > -4.82 or s["rays"][side(k)] < 2.12:
        return
    p = g.current
    span = (p.edge(k) - x) * k
    if not 1.91 < span < abs(dx) + 1.12:
        return
    if g.price(x + 1.66 * k, y, t) > 2.4:
        return
    if any(
        e.dst.kind == 2 and e.dst.y < y - 0.4 and 0 < (e.target - x) * k < 2.75 for e in g.traces
    ):
        return
    return axis(k), "continue_high_ledge"


def upper_step(g, goal):
    """A short shelf immediately over a second thin step is a usable
    launch even if the tracked opponent has just walked closer."""
    p = g.current
    if (
        not p
        or p.kind != 2
        or not goal
        or not 0.65 <= p.span() <= 3.95
        or goal["dy"] <= 3.2
        or p.dx(goal["x"]) < 2.55
    ):
        return False
    below = any(
        q.kind == 2 and 1.1 < p.y - q.y < 3.96 and q.inside(p.center(), 0.21) for q in g.nodes
    )
    return below and g.headroom(p.center(), p.y) > 3.35
