"""A drop through an observed thin floor is the only testable escape
when a wall joins the ceiling and the tracked goal is outside the pocket."""

from terrain import axis, side, sign, entities, spans


class Hatch:
    def __init__(self):
        self.active = None
        self.failures = {}
        self.last = -200

    def in_flight(self, s, t, d, agent):
        r = self.active
        if not r or r["drop"] is None:
            return
        x = s["footX"]
        y = s["footY"]
        elapsed = t - r["drop"]
        if elapsed > 150 or s["blocked"] or s["vy"] > 3:
            self.failures[r["key"]] = t + 220
            self.active = None
            return
        if s["grounded"]:
            if y < r["y"] - 1.12:
                self.failures[r["key"]] = t + 290
                self.active = None
                agent.motion.reset_flight()
                agent.motion.flight.call = None
                agent.g.pending = None
            return
        if y > r["y"] - 1.14 or s["vy"] > 0:
            return
        if not r.get("deep"):
            # A shallow intentional hop can be resumed by the normal
            # platform planner. A deep chute must first be committed to.
            if not 3.6 < s["rays"][12] < 15.9:
                return
            r["deep"] = True
        # Crossing the upper platform is not a landing. Keep the observed
        # downward route until we receive a grounded or launcher signal.
        # The central ray must still have a visible floor on a deep drop.
        if s["rays"][12] < 15.9:
            r["support"] = t
        if elapsed > 23 and t - r.get("support", -500) > 20:
            self.active = None
            return
        nearby = any(
            q["hp"] >= 1
            and abs(q["dx"]) < 3
            and abs(q["dy"]) < 1.65
            and s["rays"][side(sign(q["dx"]))] > abs(q["dx"]) - 0.28
            for q in entities(s)
        )
        if nearby:
            self.active = None
            return
        agent.motion.reset_flight()
        agent.motion.flight.call = None
        agent.g.pending = None
        d["shaft"] = r.copy()
        d["committed_drop"] = True
        return axis(r["target"] - x, 0.22), "finish_shaft"

    def straight_down(self, s, t, agent):
        """Explore a visible lower actor through the current one-way deck
        when both bounding faces extend far below a stalled ascent."""
        if (
            not s["grounded"]
            or s["blocked"]
            or s["motionClip"]
            or t - max(agent.started or 0, agent.f.last_damage) < 180
        ):
            return
        g = agent.g
        p = g.current
        if not p or p.kind != 2 or not 1.05 < p.span() < 5.8 or not p.inside(s["footX"], 0.03):
            return
        key = (round(3 * p.center()), round(p.y * 2))
        if self.failures.get(key, 0) > t or g.price(p.center(), p.y, t) > 2.0:
            return
        limits = []
        for k in (-1, 1):
            edge = p.edge(k)
            matches = []
            for col, levels in g.wall.items():
                gap = k * (col * 0.1 - edge)
                if not 0.16 < gap < 2.5 or len(levels) < 10:
                    continue
                for lo, hi in spans(levels, 8):
                    side_landing = any(
                        q.kind == 1
                        and q.inside(col / 10, 0.15)
                        and abs(q.y - hi / 10) < 0.22
                        and 0 <= p.y - q.y < 1.55
                        for q in g.nodes
                    )
                    if lo * 0.1 < p.y - 5.7 and (hi * 0.1 > p.y - 0.65 or side_landing):
                        matches.append(col / 10)
            if not matches:
                return
            limits.append(min(matches, key=lambda x: abs(x - edge)))
        left, right = limits
        if right - left > 9.0:
            return
        foes = [q for q in entities(s) if q["hp"] >= 1 and not q["immune"]]
        if any(left < q["x"] < right and -3.0 < q["y"] - p.y < 4.35 for q in foes):
            return
        below = [
            q
            for q in foes
            if left + 0.22 < q["x"] < right - 0.22
            and 6.0 < p.y - q["y"] < 15.5
            and abs(q["vy"]) < 0.65
        ]
        if not below:
            return
        aim = min(below, key=lambda a: abs(a["x"] - p.center()))
        if any(
            q.kind == 1
            and p.center() > q.left
            and p.center() < q.right
            and aim["y"] + 1.1 < q.y < p.y - 0.5
            for q in g.nodes
        ):
            return
        return dict(
            start=t,
            y=p.y,
            target=p.center(),
            span=p.span(),
            key=key,
            drop=None,
            passage=limits,
            lower=aim["uid"],
        )

    def use(self, s, t, d, o, agent):
        next_step = self.in_flight(s, t, d, agent)
        if next_step:
            return next_step
        if (
            s["blocked"]
            or not o
            or d["task"] not in ("fight", "explore", "exit", "reward")
            or o.get("popup")
        ):
            self.active = None
            return
        x, y = s["footX"], s["footY"]
        g = agent.g
        if any(
            q["hp"] >= 1
            and abs(q["dx"]) < 2.8
            and abs(q["dy"]) < 1.36
            and s["rays"][side(sign(q["dx"]))] > abs(q["dx"]) - 0.28
            for q in entities(s)
        ):
            self.active = None
            return
        if self.active:
            r = self.active
            if y < r["y"] - 1.14:
                self.active = None
                self.failures[r["key"]] = t + 290
                agent.motion.reset_flight()
                agent.motion.flight.call = None
                return
            if t - r["start"] > 244 or not s["grounded"] and s["vy"] > 1.0:
                self.failures[r["key"]] = t + 560
                self.active = None
                return
        if (
            not self.active
            and d["task"] == "fight"
            and getattr(agent, "options", {}).get("deep_exit")
        ):
            self.active = self.straight_down(s, t, agent)
            if self.active and getattr(agent, "crossing", None):
                agent.crossing.flight = None
        if not self.active:
            if (
                not s["grounded"]
                or not g.current
                or t - max(agent.started or 0, agent.f.last_damage) < 210
            ):
                return
            k = sign(o["dx"])
            if abs(o["dx"]) < 2.25 or o["dy"] < -2.65:
                return
            hit = s["rays"][side(k)]
            if hit >= min(12.0, abs(o["dx"]) - 0.54):
                return
            wall = x + hit * k
            top = g.headroom(x, y)
            if not 1.55 < top < 5.3:
                return
            # Require a solid face up to the roof, not a hanging partition.
            marks = g.wall.get(round(wall * 10), ())
            if not any(
                lo * 0.1 < y + 0.54 and hi * 0.1 >= y + top - 0.5 for lo, hi in spans(marks, 4)
            ):
                return
            options = []
            for p in g.nodes:
                key = (round(p.center() * 3), round(p.y * 2))
                if (
                    p.kind != 2
                    or p.span() < 1.08
                    or abs(p.y - y) > 0.18
                    or p.dx(x) > 7.8
                    or self.failures.get(key, 0) > t
                    or g.price(p.center(), y, t) > 2
                ):
                    continue
                a = p.center()
                if (wall - a) * k < 0.25 or s["rays"][side(sign(a - x))] < abs(a - x) - 0.28:
                    continue
                if any(g.headroom(x + (a - x) * part, y) > top + 0.65 for part in (0.24, 0.6, 1.0)):
                    continue
                options.append(
                    (p.dx(x), dict(start=t, y=y, target=a, span=p.span(), key=key, drop=None))
                )
            if not options:
                return
            self.active = min(options, key=lambda z: z[0])[1]
        r = self.active
        d["shaft"] = r.copy()
        if not s["grounded"]:
            return 0, "inside_shaft"
        if abs(x - r["target"]) > min(0.33, r["span"] * 0.27):
            return axis(r["target"] - x), "to_shaft"
        if s["motionClip"] or t - self.last < 13:
            return 0, "balance_shaft"
        self.last = t
        r["drop"] = t
        agent.motion.reset_flight()
        agent.motion.flight.call = None
        agent.g.pending = None
        return 96, "test_shaft"
