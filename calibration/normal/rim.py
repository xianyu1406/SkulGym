"""A temporary navigation option for an enclosed, observed platform.
Look for a low boundary across which another area may be explored. Never guess
that a corridor directly below is connected solely from vertical distance.
"""

from terrain import *
from barrier_routes import sealed_direction


class Rim:
    def __init__(self, floor_access=False):
        self.floor_access = floor_access
        self.pending = None
        self.failed = {}
        self.base = None

    def inspect(self, s, g, t, dx, dy):
        n = g.current
        if not n or not s["grounded"] or n.kind != 1 or dy > -4.8 or n.span() < 6.0:
            return
        if any(
            e.mode in ("drop", "fall")
            and e.dst.y < n.y - 0.6
            and e.risk < 2.3
            and g.ban.get(e.key(), 0) <= t
            for e in g.traces
        ):
            return
        options = []
        walls = 0
        closed = set()
        for direction in (-1, 1):
            wall = n.edge(direction)
            visible = [
                (abs(x * 0.1 - wall), x * 0.1, ys)
                for x, ys in g.wall.items()
                if abs(x * 0.1 - wall) < 0.56
            ]
            if not visible:
                continue
            _, face, heights = min(visible, key=lambda v: v[0])
            levels = sorted(h * 0.1 for h in heights if n.y - 0.05 <= h * 0.1 < n.y + 6)
            if not levels or min(levels) > n.y + 1.05:
                continue
            top = min(levels)
            for b in levels:
                if b - top > 1.05:
                    break
                top = b
            if top < n.y + 0.72:
                continue
            walls += 1
            closed.add(direction)
            if self.floor_access and sealed_direction(
                g, n, direction, s["footX"] + dx, s["footY"] + dy
            ):
                continue
            if top > n.y + 4.52:
                continue
            start = face - 0.56 * direction
            if (
                self.failed.get((round(face), direction), 0) > t
                or g.headroom(start, n.y) < top - n.y + 0.92
            ):
                continue
            aim = face + 1.21 * direction
            options.append(
                (
                    abs(aim - s["footX"]) + 5 * (top - n.y) + g.price(aim, top, t),
                    direction,
                    face,
                    top,
                )
            )
        if walls == 1:
            side0 = -next(iter(closed))
            view = s["rays"][side(side0)]
            if view > abs(s["footX"] - n.edge(side0)) + 0.62 or view > 15.9:
                # Continue to the untested edge, not back to the approach deck.
                self.pending = dict(
                    way=side0,
                    base=n.y,
                    target=n.y,
                    edge=n.edge(side0),
                    at=t,
                    inside=False,
                    launched=False,
                    survey=True,
                )
                return
        if not options or walls < 2 and t - g.last_expand < 145:
            return
        _, d, wall, tip = min(options)
        self.pending = dict(
            way=d, base=n.y, target=tip + 0.08, edge=wall, at=t, inside=False, launched=False
        )

    def motion(self, s, t, g, task):
        p = self.pending
        if not p:
            return
        d = p["way"]
        x = s["footX"]
        y = s["footY"]
        k = 2 if d > 0 else 1
        before = (p["edge"] - x) * d
        if p.get("survey"):
            r = s["rays"][side(d)]
            if (
                s["grounded"] and (r < 0.76 or abs(y - p["base"]) > 0.7 or g.current.kind == 2)
            ) or t - p["at"] > 440:
                self.pending = None
                return
            if (
                r > 5
                and s["grounded"]
                and s["dashReady"]
                and g.current.inside(x + 3.08 * d)
                and s["facing"] == d
                and s["motionClip"] != "Dash"
            ):
                return k + 6, "forward_probe"
            return k, "locate_open_end"
        if before < -0.45 and y > p["base"] + 0.52:
            p["inside"] = True
        expire = t - p["at"] > 460
        if (
            expire
            or y < p["base"] - 0.68
            or task in ("reward", "gear", "exit")
            or p["inside"]
            and s["grounded"]
            and before > 1.15
        ):
            if expire:
                self.failed[(round(p["edge"]), d)] = t + 390
            self.pending = None
            return
        reach = s["rays"][side(d)]
        if p["inside"]:
            if reach < 0.60 and s["grounded"]:
                self.pending = None
                return
            # Advance beyond the rim until the descending corridor is visible.
            if (
                before < -2.0
                and s["grounded"]
                and g.current
                and g.current.kind == 2
                and y <= p["target"] + 0.4
            ):
                self.pending = None
                return 96, "rim_down"
            return k, "cross_rim"
        if s["grounded"]:
            if s["motionClip"] in ("AttackA", "AttackB", "Skill", "Dash"):
                return 0, "release_rim"
            if before > 1.14:
                if before > 5.2 and s["dashReady"] and s["facing"] == d and reach > 4.0:
                    return k + 6, "run_to_rim"
                return k, "prepare_rim"
            if p["launched"] and t - p["at"] > 100:
                self.failed[(round(p["edge"]), d)] = t + 195
                self.pending = None
                return
            p["launched"] = True
            return k + 3, "climb_rim"
        if (
            s["vy"] < 3.4
            and s["airJumpCount"] == 0
            and y < p["target"] + 0.14
            and s["rays"][4] > 1.35
            and s["motionClip"] != "Dash"
        ):
            return k + 3, "clear_rim"
        return k, "aim_rim"
