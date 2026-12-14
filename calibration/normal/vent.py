"""Infer a reachable lip above an overhang from orthogonal surface returns.
This option is considered for higher, occluded goals. It is abandoned on any
active wave, visible injury, contact with the upper shelf, or failed approach.
"""

from terrain import sign, side, axis, Deck, Link


class Vent:
    def __init__(self):
        self.used = {}
        self.proposal = None
        self.launch = -500
        self.last_jump = -500
        self.stall = 0

    def visible(self, g, t, s, goal):
        x, y = s["footX"], s["footY"]
        plans = []
        for base in g.nodes:
            if base.kind not in (1, 2) or base.span() < 2.18 or not -0.45 <= base.y - y <= 3.92:
                continue
            if goal["y"] - base.y < 4.7:
                continue
            for col, pts in g.wall.items():
                wall = col / 10
                if base.dx(wall) > 1.48 or abs(wall - x) > 16:
                    continue
                skin = sorted(u / 10 for u in pts if base.y + 0.06 < u * 0.1 < base.y + 5.8)
                if len(skin) < 4:
                    continue
                bottom, top = skin[0], skin[-1]
                if not (
                    0.52 < bottom - base.y < 2.64
                    and 1.48 < top - base.y <= 4.55
                    and top - bottom > 0.53
                ):
                    continue
                # Adjacent measured underside samples distinguish a shelf
                # extending away from the opening from a narrow wall.
                roof = next(
                    (
                        bins
                        for h, bins in g.roof.items()
                        if abs(h / 10 - bottom) < 0.19 and any(abs(b - col) < 6 for b in bins)
                    ),
                    None,
                )
                if not roof:
                    continue
                for k in (1, -1):
                    if not any(2 <= (b - col) * k <= 11 for b in roof):
                        continue
                    if any(-9 <= (b - col) * k <= -2 for b in roof):
                        continue
                    pad = wall - k * 1.51
                    if not base.inside(pad, -0.24) or g.headroom(pad, base.y) < top - base.y + 1.1:
                        continue
                    tag = (col, round(base.y * 10), k)
                    if self.used.get(tag, 0) > t:
                        continue
                    clearance = g.headroom(pad, base.y)
                    path_est = abs(x - pad) + abs(y - base.y) * 1.6 + abs(pad - goal["x"]) * 0.32
                    if abs(y - base.y) < 0.5 and base.inside(x, 0.12):
                        path_est -= 12
                    plans.append(
                        (
                            path_est,
                            dict(
                                base=base,
                                point=pad,
                                lip=wall,
                                way=k,
                                y=top + 0.05,
                                started=t,
                                tag=tag,
                                launch=None,
                            ),
                        )
                    )
        return min(plans, key=lambda z: z[0])[1] if plans else None

    def abort(self, t, delay=296):
        if self.proposal:
            self.used[self.proposal["tag"]] = t + delay
        self.proposal = None

    def correct(self, s, t, d, goal, a):
        if not goal or d["task"] != "explore" or s["enemyCount"] or goal.get("kind") != "gate":
            self.proposal = None
            return
        g = a.g
        x, y = s["footX"], s["footY"]
        if self.proposal is None:
            if not s["grounded"] or goal["dy"] < 4.72 or not g.current:
                return
            self.proposal = self.visible(g, t, s, goal)
        p = self.proposal
        if not p:
            return
        floor = p["base"]
        k = p["way"]
        takeoff = p["point"]
        dx = takeoff - x
        if t - p["started"] > 440 or (t - a.latest_contact < 8 and t > p["started"] + 8):
            self.abort(t)
            return
        if p["launch"] is not None:
            if s["grounded"] and t - p["launch"] > 9:
                self.abort(t, 680 if y > floor.y + 0.56 else 192)
                return
            if t - p["launch"] > 91 or y < floor.y - 0.39:
                self.abort(t)
                return
            tip = p["lip"] + k * 0.60
            # Delay horizontal movement under the overhang until the feet
            # clear the bottom. A second jump is contingent on actual height.
            before = (p["lip"] - x) * k
            digit = axis(tip - x, 0.11) if y - floor.y > 1.12 else 0
            if (
                y < p["y"] + 0.17
                and t - self.last_jump > 12
                and s["airJumpCount"] == 0
                and s["vy"] <= 3.65
                and s["rays"][4] > 1.13
                and not s["grounded"]
            ):
                self.last_jump = t
                return 3 + digit, "vault_overhang"
            return digit, "follow_lip"
        if s["grounded"]:
            if s["motionClip"] in ("Skill", "Dash", "AttackA", "AttackB"):
                return 0, "settle_approach"
            if abs(y - floor.y) < 0.43 and floor.inside(x, 0.28):
                if abs(dx) > 0.25 and s["rays"][side(sign(dx))] > 0.58:
                    return axis(dx), "find_opening"
                if s["rays"][4] < 2.98:
                    self.abort(t)
                    return
                self.last_jump = t
                p["launch"] = t
                a.motion.reset_flight()
                a.motion.flight.call = None
                return 3, "rise_in_opening"
            if y < floor.y - 0.55 and floor.y - y < 4.5 and g.current:
                if (
                    abs(dx) > 1.32
                    and g.current.inside(x + sign(dx) * 0.65, -0.06)
                    and s["rays"][side(sign(dx))] > 0.69
                ):
                    return axis(dx), "walk_below"
                if abs(dx) < 2.8 and s["rays"][4] > 2.02:
                    self.last_jump = t
                    a.motion.reset_flight()
                    a.motion.flight.call = None
                    return 3 + axis(dx), "lift_from_below"
            if g.current and g.current.kind == 2 and abs(y - floor.y) < 0.42 and abs(dx) > 2.0:
                # Walk below a low ceiling across a visible continuous floor.
                lower = [
                    b
                    for b in g.nodes
                    if b.kind == 1
                    and b.inside(x, 0.04)
                    and b.inside(takeoff, 0.12)
                    and 1.0 < y - b.y < 4.32
                    and g.price(x, b.y, t) < 2.9
                ]
                if lower:
                    return 96, "cross_below"
        elif t - self.last_jump < 86 and y < floor.y + 0.58:
            if (
                t - self.last_jump > 10
                and s["airJumpCount"] == 0
                and s["vy"] < 3.28
                and floor.y - y > 0.04
                and s["rays"][4] > 2.18
            ):
                self.last_jump = t
                return 3 + axis(dx), "lift_to_opening"
            return axis(dx, 0.15), "align_opening"
        return
