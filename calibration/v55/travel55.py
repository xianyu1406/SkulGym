"""Short-horizon routing from current sensors, with feedback at touchdown."""

from common55 import *
from adjust54 import ExitGraph


def xy(s):
    return (s["footX"], s["footY"])


def delta(p, q):
    return math.hypot(q[0] - p[0], q[1] - p[1])


def bucket(p):
    return (round(p[0] / 1.4), round(p[1]))


def waypoint(s, p):
    return dict(x=p[0], y=p[1], dx=p[0] - s["footX"], dy=p[1] - s["footY"], kind="gate")


class Travel(ExitGraph):
    def __init__(self):
        super().__init__()
        self.takeoff = None
        self.failure = Counter()
        self.ban = {}
        self.recover = None
        self.cycle = None
        self.last_report = None
        self.platforms = set()
        self.stand = None

    def observe(self, s, t):
        if not s["grounded"]:
            return
        here = xy(s)
        self.stand = here
        self.stands[round(here[0] * 2), round(here[1] * 2)] = (*here, 0.98)
        self.platforms.add(bucket(here))
        if self.takeoff is None:
            return
        fly = self.takeoff
        if t - fly["t"] < 7:
            return
        self.takeoff = None
        start = fly["from"]
        same = abs(start[1] - here[1]) < 0.48 and abs(start[0] - here[0]) < 1.05
        gain = delta(start, fly["to"]) - delta(here, fly["to"])
        failed = same or (gain < 0.14 and abs(here[1] - start[1]) < 0.48)
        edge = (bucket(start), bucket(fly["to"]))
        if failed:
            self.failure[edge] += 1
            if self.failure[edge] >= 2:
                self.ban[edge] = (t + 196, fly["rays"])
                self.recover = (here, fly["to"], t + 100, self.failure[edge])
        else:
            self.failure.pop(edge, None)
            if self.recover and abs(start[1] - here[1]) > 0.6:
                self.recover = None
        self.last_report = fly | dict(
            at=t,
            actual=here,
            error=round(delta(here, fly["aim"]), 4),
            gain=round(gain, 4),
            failed=failed,
            repeat=self.failure[edge],
            disabled=edge in self.ban,
        )

    def guide(self, s, t, goal, path=None):
        here = xy(s)
        end = (goal["x"], goal["y"])
        path = self.plan(goal) if path is None else path
        dest = end
        method = "direct"
        edge = (bucket(here), bucket(end))
        rays = tuple(round(s["rays"][k], 1) for k in (0, 2, 4, 6, 8))
        if self.recover and (self.recover[2] <= t or delta(end, self.recover[1]) > 2.4):
            self.recover = None
        if edge in self.ban:
            until, old = self.ban[edge]
            if t >= until or max(abs(a - b) for a, b in zip(rays, old)) > 1.7:
                del self.ban[edge]
                self.failure[edge] = 0
                if self.recover and delta(here, self.recover[0]) < 1:
                    self.recover = None
        rise = end[1] - here[1]
        direction = 1 if end[0] >= here[0] else -1
        forward = s["rays"][0 if direction > 0 else 8]
        # An inaccessible wall may continue above double-jump height. A blocked landing
        # must try a lower connection even if the ultimate target is at the same height.
        if (
            s["grounded"]
            and self.recover
            and forward < 1.0
            and abs(goal["dx"]) > 2
            and t >= self.descend_cooldown
        ):
            self.recover = None
            self.descend_cooldown = t + 100
            self.under = t + 20
            self.takeoff = dict(
                t=t,
                **{"from": here, "to": end},
                aim=(here[0], here[1] - 2.4),
                method="wall_bypass",
                nav="drop",
                rays=rays,
            )
            return 96, "wall_drop", path | dict(aim=dest, method="wall_bypass")
        # When the selected actor is lower and beyond a wall, search below before climbing.
        if (
            s["grounded"]
            and rise < -1.4
            and forward < abs(goal["dx"]) - 0.2
            and self.descend_cooldown <= t
        ):
            self.descend_cooldown = t + 40
            self.under = t + 22
            self.takeoff = dict(
                t=t,
                **{"from": here, "to": end},
                aim=(here[0], end[1]),
                method="lower_corridor",
                nav="drop",
                rays=rays,
            )
            return 96, "test_drop", path | dict(aim=dest, method="lower_corridor")
        if (
            t < self.under
            and rise < -0.6
            and forward < abs(goal["dx"])
            and goal.get("kind") != "gate"
        ):
            return (2 if direction > 0 else 1), "lower_route", path
        if s["grounded"] and (rise > 4.68 or self.recover or edge in self.ban):
            direction = 1 if end[0] >= here[0] else -1
            candidates = [(x, y, c) for x, y, c in self.nodes[1:]]
            # An observed object at another height can suggest a floor, never certify one.
            candidates.extend((x["x"], x["y"] - 0.18, 0.62) for x in obj(s))
            points = [
                (x, y, c)
                for x, y, c in candidates
                if 0.85 < y - here[1] < 4.6
                and 0.85 < abs(x - here[0]) < 12
                and (bucket(here), bucket((x, y))) not in self.ban
                and (not self.recover or delta((x, y), self.recover[0]) > 1.4)
            ]
            if rise > 4.68:
                toward = [
                    v
                    for v in points
                    if abs(v[0] - end[0]) < abs(goal["dx"]) + 0.35 or abs(v[0] - end[0]) < 3.8
                ]
                if toward:
                    points = toward
                elif forward > 2.1 and abs(goal["dx"]) > 2.6:
                    return (2 if direction > 0 else 1), "search_below", path
                else:
                    points = []
            if points:
                pick = min(points, key=lambda v: delta(v, end) + delta(v, here) * 0.37 - 2 * v[2])
                dest = pick[:2]
                method = "intermediate"
            elif self.recover or edge in self.ban:
                origin, _, _, n = self.recover or (here, end, t, self.failure[edge])
                if n >= 5 and delta(origin, here) < 0.8:
                    return 0, "route_exhausted", path
                retreat = origin[0] - direction * min(4.0, 1.6 + 0.54 * n)
                if (here[0] - retreat) * direction > 0.28 and s["rays"][
                    8 if direction > 0 else 0
                ] > 0.36:
                    return (
                        (1 if direction > 0 else 2),
                        "backoff",
                        path | dict(aim=(retreat, here[1])),
                    )
                self.recover = None
                dest = (origin[0] + direction * 2.6, origin[1] + min(4, max(1.5, rise)))
                method = "alternate"
            elif rise > 4.68:
                dest = (here[0] + direction * min(4.1, max(1.6, abs(goal["dx"]))), here[1] + 3.4)
                method = "survey_edge"
        if not s["grounded"] and t < self.under:
            return (2 if direction > 0 else 1), "underpass", path
        if dest != end:
            goal = waypoint(s, dest)
            path = path | dict(points=[(*dest, 0.55)], move=method)
        cmd, nav = super().navigate(s, t, goal, path, True)
        # Uphill air attacks can lock out the second jump. Secure altitude first.
        if (
            nav == "air_attack"
            and self.obstacle
            and s["airJumpCount"] == 0
            and 0 < t - self.jump_tick <= 32
            and self.landing
            and self.landing[1] > here[1] + 0.14
        ):
            cmd = (
                0
                if abs(self.landing[0] - here[0]) < 0.25
                else (2 if self.landing[0] > here[0] else 1)
            )
            nav = "preserve_jump"
        if cmd in (3, 4, 5, 96) and s["grounded"]:
            aim = self.landing if cmd != 96 and self.landing else dest
            self.takeoff = dict(
                t=t, **{"from": here, "to": end}, aim=aim, method=method, nav=nav, rays=rays
            )
        if nav == "approach" and not cmd and abs(goal["dx"]) > 0.13 and goal.get("kind") == "gate":
            cmd = 2 if goal["dx"] > 0 else 1
        return cmd, nav, path | dict(aim=dest, method=method, banned=edge in self.ban)

    def cancel(self, t):
        if self.takeoff and self.takeoff["t"] == t:
            self.takeoff = None
