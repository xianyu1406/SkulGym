"""Grounded launch and feedback after the controller actually leaves a platform."""

from terrain import *
from aerial import Transfer
import underhang


def hold(s):
    return s["motionClip"] in ("AttackA", "AttackB", "JumpAttack", "SkullThrowing")


def drift(s, dx, toward=0.12):
    return axis(dx, toward)


def move(d):
    return 2 if d > 0 else 1


class Motion:
    def __init__(self, g, strategy="probe"):
        self.flight = Transfer(strategy)
        self.g = g
        self.last_launch = -100
        self.last_dash = -100
        self.leg = None
        self.low_arc = None
        self.leg_history = []
        self.explored = {}
        self.last_command = None
        self.scout = None
        self.previous = None
        self.wait = 0
        self.returning = 0
        self.stale_since = 0
        self.memory = {}
        self.intent = None
        self.old_route = None
        self.info = {}

    def reset_flight(self):
        self.leg = None
        self.low_arc = None

    def launch(self, s, t, goal, e, cmd):
        proposal = underhang.plan(s, t, e, self.g)
        if underhang.wait_for_charge(s, t, proposal):
            self.info["underhang"] = proposal
            return 0, "await_clearance"
        # A near-ready charge can become available during the first jump.
        # Do not drop the flight plan just because it was not ready on takeoff.
        reserved = proposal and (
            s["dashReady"]
            or getattr(self, "early_charge", False)
            and 0 < s["dashCd"] * 42 <= proposal["launch"] - 1
        )
        self.low_arc = proposal if reserved else None
        if self.low_arc:
            self.info["underhang"] = self.low_arc
        self.g.start(s, t, e, goal)
        self.flight.launch(s, t, e, goal, self.g)
        if e.mode == "rise" and e.src.kind == 2 and e.dst.kind == 2:
            from gap import rerank

            rerank(s, t, e, self.flight)
        self.leg = e
        self.last_launch = t
        self.leg_history.append((t, e))
        return cmd, e.mode

    def can_jump(self, s, t):
        if t - self.last_launch < 10 or hold(s) or s["blocked"]:
            return False
        if s["motionClip"] == "Dash" and t - self.last_dash <= 8:
            return False
        return s["grounded"] or s["airJumpCount"] == 0

    def dash(self, s, t, dx):
        if s["motionClip"] == "Dash" or not s["dashReady"] or t - self.last_dash < 13:
            return False
        if abs(dx) < 1.95 or sign(dx) * s["facing"] < 0:
            return False
        return s["rays"][side(sign(dx))] > 1.95

    def steer(self, s, t, goal):
        x, y = s["footX"], s["footY"]
        vy = s["vy"]
        g = self.g
        e = self.leg
        if self.low_arc:
            hint = underhang.feedback(s, t, self.low_arc)
            if hint:
                self.info.update(
                    underhang=self.low_arc, air_target=(self.low_arc["x"], self.low_arc["y"])
                )
                if hint[0] in (6, 7, 8):
                    self.last_dash = t
                return hint
            self.low_arc = None
        proposal = self.flight.steer(s, t)
        if proposal and not g.rise:
            self.info.update(air_target=(self.flight.call["aim"], self.flight.call["y"]))
            if proposal[1] == "fly_boost":
                self.last_dash = t
            if proposal[1] == "fly_double":
                self.last_launch = t
            return proposal
        if g.rise and y > g.rise[1] - 0.6 and t - g.rise[2] < 72:
            # Select the next observed landing, accounting for the live upward impulse.
            if e is None or e.mode != "bounce":
                z = g.grounded
                h = z[1] if z else y
                top = h + 9.5
                src = Deck(x - 0.5, x + 0.5, h, 4)
                feasible = [n for n in g.nodes if h + 0.8 < n.y < top and n.dx(x) < 7.0]
                # A launch may reveal only the far side of an overhang.
                # Use its visible end as an exploration target when all known
                # alternatives lead away from the requested higher deck.
                dx = goal["x"] - x
                if (
                    abs(dx) > 3.25
                    and goal["y"] > h + 1.0
                    and not any(
                        (n.center() - x) * dx > 0 and n.dx(goal["x"]) < abs(dx) - 0.36
                        for n in feasible
                    )
                ):
                    toward = sign(dx)
                    visible = [
                        (abs(k * 0.1 - x), k * 0.1, max(ys) * 0.1)
                        for k, ys in g.wall.items()
                        if 0.62 < (k * 0.1 - x) * toward < 3.55
                        and any(h + 2.0 < v * 0.1 < h + 8.0 for v in ys)
                    ]
                    if visible:
                        _, edge, hits = min(visible)
                        aim = edge + toward * 1.12
                        feasible = [Deck(aim - 0.78, aim + 0.78, h + 8.1, 5)]
                if feasible:

                    def price(n):
                        return (
                            n.dx(goal["x"])
                            + abs(goal["y"] - n.y) * 1.2
                            + 0.13 * n.dx(x)
                            + g.price(n.secure(x), n.y, t)
                        )

                    best = min(feasible, key=price)
                    e = Link(src, best, "bounce", x, best.secure(goal["x"], 1.3), 65, 0, 0.25)
                    self.leg = e
                    g.start(s, t, e, goal)
                else:
                    e = None
        if e and (
            t - self.last_launch > 200 and e.mode != "bounce" or y < e.dst.y - 5.1 and vy < 0
        ):
            self.leg = None
            e = None
        if (
            not e
            and self.scout
            and t <= self.scout[2]
            and -1.25 < y - self.scout[1] < 0.18
            and goal["dy"] < -3.5
        ):
            direction = self.scout[0]
            if s["rays"][side(direction)] > 0.67:
                return move(direction), "continue_over_lip"
            return 0, "hold_shaft"
        # When initially falling without a route, protect the nearest useful top.
        if not e:
            aim = goal["x"]
            h = goal["y"]
            options = [
                n
                for n in g.nodes
                if y - 6.0 < n.y < y + (2.29 if not s["airJumpCount"] else 0.2) and n.dx(x) < 4.3
            ]
            if options:

                def value(n):
                    return (
                        n.dx(aim)
                        + 1.25 * abs(h - n.y)
                        + 0.1 * n.dx(x)
                        + 1.8 * g.price(n.secure(x), n.y, t)
                    )

                best = min(options, key=value)
                if (best.y < h + 1 or h < y - 2.5 or y < h - 0.2) and not (
                    h < y - 1.8 and best.y > y - 0.25
                ):
                    aim = best.secure(aim, 0.82)
                    h = best.y
            dx = aim - x
            dy = h - y
        else:
            aim = e.target
            h = e.dst.y
            dx = aim - x
            dy = h - y
            if (
                e.mode == "drop"
                and h < e.src.y - 0.6
                and y < e.src.y - 0.22
                and goal["y"] < y - 3.5
                and abs(goal["dx"]) > 2.0
            ):
                d = sign(goal["dx"])
                if s["rays"][side(d)] > 1.0:
                    return move(d), "through_lower"
            if e.mode == "fall" and y > e.src.y - 0.63 and not e.src.inside(x, -0.1):
                direction = sign(e.depart - e.src.center())
                return move(direction), "clear_edge"
        self.info.update(air_target=(aim, h), vy=round(vy, 2))
        d = axis(dx, 0.155)
        if s["motionClip"] == "Dash":
            return d, "dash_glide"
        reach = s["rays"][side(sign(dx))]
        need_up = dy > 0.10
        # Re-evaluate the apex every tick group, including slowed motion and ceilings.
        surplus = vy * vy / 80 if vy > 0 else 0
        if self.can_jump(s, t) and s["rays"][4] > 1.03:
            if (need_up and vy < 3.65 and dy > surplus - 0.05 and dy < 5.4) or (
                e
                and e.mode in ("bridge", "rise", "bounce")
                and dy >= -1.15
                and abs(dx) > 1.7
                and vy < -1
                and reach > 1
            ):
                self.last_launch = t
                return 3 + d, "extend"
            if (
                dy >= -0.3
                and dy < 2.4
                and vy < -0.3
                and abs(dx) > 1.15
                and (e and e.mode == "bridge" or g.price(x, y - 1.4, t) > 0)
            ):
                self.last_launch = t
                return 3 + d, "preserve_height"
        if (
            self.dash(s, t, dx)
            and abs(dx) > 2.38
            and vy < 4.8
            and reach > 2.5
            and dy < 0.06
            and dy > -1.72
        ):
            if e and e.mode in ("rise", "bridge", "bounce") or abs(dx) > 3.35:
                self.last_dash = t
                return 6 + d, "traverse"
        if (
            not e
            and abs(goal["dx"]) < 1.22
            and -0.74 < goal["dy"] < 0.82
            and goal.get("uid")
            and vy < 0
            and not hold(s)
        ):
            return 9 + axis(goal["dx"]), "descending_strike"
        return d, "approach_landing"

    def execute(self, s, t, goal, e):
        x, y = s["footX"], s["footY"]
        here = self.g.current
        dst = e.dst
        if dst.kind == 2:
            # If a thin secondary surface can launch us away from an actor,
            # shift the aim to the unobstructed portion of the receiving deck.
            patches = [
                u
                for u in self.g.nodes
                if u.kind == 4 and 0.28 < u.y - dst.y < 0.66 and u.inside(e.target, 0.55)
            ]
            if patches:
                aims = [
                    v
                    for v in (
                        dst.secure(goal["x"], 0.70),
                        dst.secure(dst.left, 0.82),
                        dst.secure(dst.right, 0.82),
                        dst.center(),
                    )
                    if all(not n.inside(v, 0.57) for n in patches)
                ]
                if aims:
                    e = e._replace(
                        target=min(aims, key=lambda v: abs(v - goal["x"]) + 0.05 * abs(v - x))
                    )
        self.info.update(aim=(e.target, dst.y), edge=e.row(), backup=self.safe_landing(s, t, e))
        if e.mode == "settle":
            return axis(e.target - x), "watch_landing"
        if e.mode == "walk":
            return axis(e.target - x), "walk_through"
        if e.mode == "fall":
            k = sign(e.depart - e.src.center())
            if abs(e.depart - x) > 0.92:
                return move(k), "to_edge"
            return self.launch(s, t, goal, e, move(k))
        if e.mode == "drop":
            if abs(e.depart - x) > 0.27:
                return axis(e.depart - x), "to_hatch"
            if hold(s) or t - self.last_launch < 13:
                return 0, "wait_drop"
            return self.launch(s, t, goal, e, 96)
        if e.mode == "bounce":
            return axis(e.depart - x), "on_pad"
        gap = e.target - x
        dx = e.depart - x
        if e.mode == "pad":
            if abs(gap) > 2.72 and here.inside(x + sign(gap) * 0.54):
                return axis(gap), "approach_pad"
            if s["footY"] > dst.y - 0.26:
                return 0, "on_pad"
        else:
            # Do not leave a known step while still trying to position a jump.
            if (
                abs(dx) > 0.38
                and abs(gap) > 3.18
                and here.inside(x + sign(dx) * 0.49, -0.02)
                and s["rays"][side(sign(dx))] > 0.58
            ):
                return axis(dx), "setup"
            if (
                dst.kind == 1
                and dst.inside(x, -0.1)
                and dst.y > y + 0.4
                and abs(dx) > 0.36
                and here.inside(x + sign(dx) * 0.36)
            ):
                return axis(dx), "clear_under"
        if not self.can_jump(s, t):
            return 0, "enable_jump"
        direction = axis(gap)
        if (
            s["rays"][4] < 1.6
            and dst.y > y + 0.8
            and abs(gap) > 1
            and here.inside(x + sign(gap) * 0.47)
        ):
            return direction, "head_clear"
        return self.launch(s, t, goal, e, 3 + direction)

    def safe_landing(self, s, t, e):
        x = s["footX"]
        y = s["footY"]
        opts = [
            m
            for m in self.g.nodes
            if m != e.dst and m.dx(x) < 3.8 and abs(m.y - y) < 4.4 and m.kind != 4
        ]
        if not opts:
            return None
        return min(
            opts, key=lambda m: m.dx(x) + abs(m.y - y) * 0.5 + self.g.price(m.secure(x), m.y, t)
        )

    def explore(self, s, t, goal):
        x, y = s["footX"], s["footY"]
        dx = goal["x"] - x
        dy = goal["y"] - y
        g = self.g
        here = g.current
        d = sign(dx)
        if dy < -1:
            if self.scout and (t > self.scout[2] or abs(self.scout[1] - y) > 1.1):
                self.scout = None
            if self.scout:
                d = self.scout[0]
            wall = s["rays"][side(d)]
            if wall < 0.63 or (
                self.scout and t - g.last_move > 46 and t - self.scout[2] + 325 > 46
            ):
                self.explored[(round(y), d)] = t
                d = -d
                self.scout = (d, y, t + 325)
            elif not self.scout:
                choices = []
                for k in (-1, 1):
                    r = s["rays"][side(k)]
                    seen = self.explored.get((round(y), k), -500)
                    options = [
                        e for e in g.traces if e.mode in ("drop", "fall") and (e.depart - x) * k > 0
                    ]
                    choices.append(
                        (
                            (
                                1.3 * (dx * k > 0)
                                + min(r, 5.0)
                                + 0.4 * bool(options)
                                - 5 * (t - seen < 330)
                            ),
                            k,
                        )
                    )
                _, d = max(choices)
                self.scout = (d, y, t + 325)
            if here.kind == 2 and t - self.last_launch > 20 and not hold(s):
                e = Link(here, Deck(x - 0.52, x + 0.52, y - 3, 0), "drop", x, x, 45, 0, 1)
                return self.launch(s, t, goal, e, 96)
            if s["rays"][side(d)] > 4.6 and self.dash(s, t, d * 5) and here.inside(x + 3 * d):
                self.last_dash = t
                return 6 + move(d), "search_fast"
            return move(d), "survey_lower"
        if dy > 0.55 and abs(dx) < 5.7 and dy < 4.7 or s["rays"][side(d)] < 1.4 and abs(dx) > 1.65:
            if self.can_jump(s, t):
                future = Deck(goal["x"] - 0.55, goal["x"] + 0.55, goal["y"], 0)
                e = Link(here, future, "rise", x, goal["x"], 52, 0, 1.0)
                if g.edge_errors[e.key()] >= 2 and t - g.last_expand > 95:
                    d = -d
                    return move(d), "retreat"
                return self.launch(s, t, goal, e, 3 + move(d))
        if (
            abs(dx) > 5
            and self.dash(s, t, dx)
            and here.inside(x + d * 3)
            and s["rays"][side(d)] > 3
        ):
            self.last_dash = t
            return move(d) + 6, "approach_fast"
        if abs(dx) < 0.6 and dy > 1.5:
            d = 1 if s["rays"][0] > s["rays"][8] else -1
        return move(d), "survey_upper" if dy > 1 else "survey"
