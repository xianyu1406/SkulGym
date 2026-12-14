"""Vertical transport through occluded ledges for the visible high exit.
Infers low steps from the first connected band of a side wall; higher,
disconnected pieces are roofs and should not veto a step at foot level.
"""

from terrain import sign, axis, side, Deck, Link


class Ascent:
    def __init__(self):
        self.flight = None
        self.choices = []
        self.missed = {}
        self.pause = {}
        self.last_jump = -200
        self.highest = None
        self.since = None
        self.cache = None
        self.impact = 0

    def wall_top(self, graph, wall, y):
        points = graph.wall.get(round(10 * wall), set())
        levels = sorted(b / 10 - y for b in points if y + 0.04 <= b / 10 < y + 6.15)
        if len(levels) < 2 or levels[0] > 1.14:
            return
        h = levels[0]
        for u in levels[1:]:
            if u - h > 0.92:
                break
            h = u
        if 0.48 < h < 4.58:
            return y + h + 0.04

    def supports(self, s, t, a, o):
        g = a.g
        x, y = s["footX"], s["footY"]
        here = g.current
        rows = []
        for e in g.traces:
            if e.mode not in ("rise", "pad", "bounce"):
                continue
            if e.dst.y < y + 0.61 and e.mode != "pad":
                continue
            if e.risk > 2.5 or g.ban.get(e.key(), 0) > t:
                continue
            height = e.dst.y - y
            if e.mode == "rise" and height > 4.64:
                continue
            if e.mode == "rise" and g.headroom(e.depart, y) < min(height + 0.50, 2.88):
                continue
            tag = ("deck", round(e.dst.center()), round(e.dst.y))
            if self.pause.get(tag, 0) > t:
                continue
            price = (
                abs(e.depart - x)
                + 0.63 * abs(o["x"] - e.target)
                - 3.8 * min(4, height)
                - 2 * int(e.mode == "pad")
            )
            rows.append(
                (price + 7 * self.missed.get(tag, 0), tag, e.depart, e.target, e.dst.y, e.mode, e)
            )
        for k in (-1, 1):
            face = x + k * s["rays"][side(k)]
            if abs(face - x) > 14.7 or abs(face - here.edge(k)) > 1.12:
                continue
            lip = self.wall_top(g, face, y)
            if lip is None:
                continue
            # During approach use the take-off aperture, not the clearance
            # measured under a roof somewhere else on this shelf.
            jump = face - k * 1.18
            if g.headroom(jump, y) < min(lip - y + 0.89, 3.8):
                continue
            height = lip - y
            linear = face + k * 0.65
            hit = next(
                (
                    p
                    for p in g.nodes
                    if p.kind in (1, 2) and abs(p.y - lip) < 0.35 and p.inside(linear, 0.42)
                ),
                None,
            )
            if hit:
                linear = hit.secure(linear, 0.53)
                lip = hit.y
            tag = ("wall", round(face * 4), round(y))
            if self.pause.get(tag, 0) > t:
                continue
            price = abs(jump - x) + 0.54 * abs(o["x"] - linear) - 3.75 * height - 0.35
            rows.append((price + 7 * self.missed.get(tag, 0), tag, jump, linear, lip, "wall", None))
        return rows

    def close(self, success, t):
        if self.flight is not None:
            tag = self.flight["tag"]
            if not success:
                self.missed[tag] = self.missed.get(tag, 0) + 1
                self.pause[tag] = t + min(209, 17 + self.missed[tag] * 20)
            self.flight = None

    def guide(self, s, t, d, a, o):
        if (
            not o
            or d["task"] not in ("exit", "explore")
            or o.get("kind") != "gate"
            or not o.get("gate")
            or o.get("popup")
            or s["blocked"]
        ):
            self.flight = None
            return
        g = a.g
        x, y = s["footX"], s["footY"]
        if not self.flight and (o["dy"] < 1.4 or abs(o["dx"]) > 17):
            return
        if s["grounded"] and g.current:
            if self.highest is None or y > self.highest + 0.48:
                self.highest = y
                self.since = t
            if self.flight:
                p = self.flight
                if t - p["t"] < 7:
                    return axis(p["aim"] - x), "clear_stair"
                self.close(y - p["base"] > 0.54, t)
            if o["dy"] <= 1.12:
                return
            opts = self.supports(s, t, a, o)
            self.choices = [
                (round(z, 2), tag, round(dep, 2), round(aim, 2), round(h, 2), mode)
                for z, tag, dep, aim, h, mode, e in opts
            ]
            if s["motionClip"] in ("Skill", "Dash", "AttackA", "AttackB"):
                return 0, "let_motion_end"
            if opts:
                _, tag, dep, aim, h, mode, e = min(opts, key=lambda q: q[0])
                if mode in ("pad", "bounce"):
                    return a.motion.execute(s, t, o, e)
                if (
                    abs(dep - x) > 0.34
                    and g.current.inside(x + sign(dep - x) * 0.32, -0.01)
                    and s["rays"][side(sign(dep - x))] > 0.46
                ):
                    return axis(dep - x), "seek_step"
                if s["rays"][4] < 1.67 and abs(dep - x) > 0.09:
                    return axis(dep - x, 0.08), "uncover_step"
            elif (
                o["dy"] > 3.8
                and abs(o["dx"]) < 2.62
                and s["rays"][4] > 4.2
                and t - self.last_jump > 52
                and t - self.since > 21
            ):
                # A clear upward ray can reveal a previously hidden lip.
                tag = ("shaft", round(x), round(y))
                if self.pause.get(tag, 0) > t:
                    return
                aim = g.current.secure(o["x"], 0.42)
                h = y + 4.27
                mode = "probe"
            else:
                return
            if t - self.last_jump < 9:
                return 0, "prepare_step"
            self.flight = dict(t=t, base=y, tag=tag, aim=aim, y=h, mode=mode)
            self.last_jump = t
            a.motion.reset_flight()
            a.motion.flight.call = None
            a.motion.last_launch = t
            return 3 + axis(aim - x), "ascend_step"
        if not self.flight:
            return
        p = self.flight
        if t - p["t"] > 101 or y < p["base"] - 0.92 or s["vy"] > 16.0:
            self.close(False, t)
            return
        dx = p["aim"] - x
        dy = p["y"] - y
        if p["mode"] == "probe" and y - p["base"] > 1.0:
            candidates = [
                q
                for q in g.nodes
                if q.kind in (1, 2) and p["base"] + 1.4 < q.y < p["base"] + 4.66 and q.dx(x) < 3.35
            ]
            if candidates:
                pick = max(candidates, key=lambda k: k.y - 0.18 * k.dx(o["x"]))
                p["mode"] = "revealed"
                p["aim"] = pick.secure(x, 0.56)
                p["y"] = pick.y
                dx, dy = p["aim"] - x, p["y"] - y
        k = axis(dx, 0.104)
        if (
            s["airJumpCount"] == 0
            and dy > 0.06
            and s["vy"] < 3.48
            and t - self.last_jump > 11
            and s["rays"][4] > 1.22
        ):
            self.last_jump = t
            a.motion.last_launch = t
            return 3 + k, "finish_step"
        if (
            abs(dx) > 2.38
            and -0.92 < dy < -0.085
            and s["dashReady"]
            and s["vy"] < 0.45
            and s["facing"] == sign(dx)
            and s["rays"][side(sign(dx))] > 2.7
            and s["motionClip"] != "Dash"
        ):
            return 6 + k, "traverse_step"
        return k, "settle_on_step"
