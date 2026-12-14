"""Graph of actual standing regions, with directed transitions and bounded frontier probes."""

from common56 import *
from surface55 import Surfaces
from travel55 import xy, bucket, delta


def cell(p):
    return round(p[0] / 1.4), round(p[1] * 2)


def horizontal(sign):
    return 2 if sign > 0 else 1


def side(sign):
    return 0 if sign > 0 else 8


class Connections(Surfaces):
    def __init__(self, price):
        super().__init__()
        self.price = price
        self.anchor = None
        self.visits = Counter()
        self.links = defaultdict(dict)
        self.failures = Counter()
        self.last_failure = {}
        self.attempt = None
        self.last_transition = None
        self.front = None
        self.blocked_dir = {}
        self.progress = 0
        self.budgets = Counter()
        self.candidates = []
        self.jam = 0
        self.prevfoot = None
        self.impulse = None
        self.retrace = None
        self.plateau = Counter()

    def observe(self, s, t):
        super().observe(s, t)
        if self.attempt:
            self.attempt["head"] |= bool(s.get("ceiling"))
            self.attempt["air"] |= not s["grounded"]
        if not s["grounded"]:
            # Position feedback supersedes the stale landing point if velocity is
            # outside the calibrated voluntary jump envelope.
            if s["vy"] > 15.5:
                self.impulse = (s["footX"], s["footY"], t)
                self.launch = None
                self.landing = None
            return
        self.impulse = None
        here = xy(s)
        loc = cell(here)
        if not self.visits[loc]:
            self.progress = t
        self.visits[loc] += 1
        if self.anchor and loc != cell(self.anchor):
            self.links[cell(self.anchor)][loc] = t
            self.progress = t
        self.anchor = here
        if (
            self.attempt
            and t - self.attempt["t"] >= 6
            and (self.attempt["air"] or t - self.attempt["t"] >= 17)
        ):
            a = self.attempt
            self.attempt = None
            start = a["origin"]
            gain = start[1] - here[1]
            ok = (
                gain > 0.65 if a["cmd"] == 96 else abs(gain) > 0.65 or abs(here[0] - start[0]) > 1.1
            )
            edge = (cell(start), a["direction"], a["cmd"] == 96)
            if not ok:
                self.plateau[loc] += 1
                self.failures[edge] += 1
                self.last_failure[edge] = t
            self.last_transition = a | dict(
                landed=here,
                at=t,
                changed=ok,
                drop=bool(a["cmd"] == 96 and gain > 0.65),
                failures=self.failures[edge],
                error=round(delta(here, a["expected"]), 3),
            )
        if self.front and abs(here[1] - self.front[1]) > 0.8 and here[1] < self.front[1]:
            self.front = (self.front[0], here[1], min(t + 128, self.front[2] + 38))

    def tried(self, s, t, direction, drop):
        edge = cell(xy(s)), direction, drop
        return self.failures[edge] if t - self.last_failure.get(edge, -9999) < 360 else 0

    def cover(self, s, direction):
        x, y = xy(s)
        vals = [
            (a, b, k)
            for a, b, k in self.samples
            if k in (1, 2) and abs(a - x) < 0.50 and abs(y - b) < 0.30
        ]
        if any(k == 2 for _, _, k in vals):
            return "platform"
        if vals:
            return "solid"
        return "unknown"

    def choices(self, s, t, goal):
        x, y = xy(s)
        terrain = self.cover(s, 1)
        out = []
        for direction in [-1, 1]:
            r = s["rays"][side(direction)]
            frontier = min(6.0, max(0.08, r - 0.34))
            next_x = x + direction * frontier
            fresh = not self.visits[cell((next_x, y))]
            confirmed = bool(self.links[cell((x, y))].get(cell((next_x, y))))
            blocked = self.blocked_dir.get((round(2 * y), direction), 0) > t
            recent = self.tried(s, t, direction, False)
            distance = abs(goal["x"] - next_x)
            risk = self.price(next_x, y, t) if self.price else 0.0
            predictable = confirmed or r > 3.0
            score = (
                (2.0 if fresh else 0)
                + min(4, r) * 0.65
                + 0.35 * confirmed
                + 0.22 * (direction * goal["dx"] > 0)
                - 3.5 * (r < 0.7)
                - 1.4 * recent
                - 5 * blocked
            )
            out.append(
                dict(
                    move="scan",
                    direction=direction,
                    point=(next_x, y),
                    feasibility=round(score, 3),
                    risk=round(risk, 3),
                    eta=round(12 * (frontier + distance)),
                    uncertainty=0.3 if predictable else 0.8,
                )
            )
        attempts = max(self.tried(s, t, d, True) for d in [-1, 0, 1])
        out.append(
            dict(
                move="drop",
                direction=0,
                point=(x, y - 3),
                feasibility=round(
                    (6 if terrain == "platform" else -4 if terrain == "solid" else 1.4)
                    - 4 * attempts,
                    3,
                ),
                risk=round(self.price(x, y - 3, t) if self.price else 0.0, 3),
                eta=round(26 + abs(goal["dx"]) * 12),
                uncertainty=0.8 if terrain == "unknown" else 0.25,
            )
        )
        return out

    def descend(self, s, t, goal, path):
        x, y = xy(s)
        dx = goal["x"] - x
        dy = goal["y"] - y
        target = (goal["x"], goal["y"])
        if s["grounded"]:
            self.candidates = self.choices(s, t, goal)
            best = max(
                self.candidates,
                key=lambda a: (
                    int(a["feasibility"] >= 2.4),
                    a["feasibility"] - 0.15 * a["risk"] - 0.001 * a["eta"],
                ),
            )
            if self.front and (self.front[2] < t or self.jam >= 5):
                self.blocked_dir[round(2 * y), self.front[0]] = t + 160
                self.front = None
            if best["move"] == "drop" and best["feasibility"] > 1.5 and t - self.last_drop >= 32:
                self.last_drop = t
                self.front = None
                return 96, "supported_drop", path | dict(aim=best["point"], move="drop")
            if not self.front:
                choice = max(
                    self.candidates[:2],
                    key=lambda q: q["feasibility"] - 0.15 * q["risk"] - 0.001 * q["eta"],
                )
                sign = choice["direction"]
                self.front = (sign, y, t + 205)
                self.budgets[round(y)] += 1
            sign = self.front[0]
            wall = s["rays"][side(sign)]
            if wall < 0.7:
                self.blocked_dir[round(2 * y), sign] = t + 340
                self.front = (-sign, y, t + 230)
                sign = -sign
            if self.budgets[round(y)] > 5 and self.still >= 3 and t - self.last_jump > 24:
                self.budgets[round(y)] = 0
                self.jump_tick = self.last_jump = t
                self.obstacle = True
                self.landing = (x + sign * 3.6, y + 2.8)
                return 3 + horizontal(sign), "probe_lip", path | dict(aim=self.landing)
            key = horizontal(sign)
            why = "backtrack" if dx * sign < 0 else "seek_descent"
            if (
                wall > 5
                and abs(dx) > 6
                and s["dashReady"]
                and s["facing"] == sign
                and s["motionClip"] != "Dash"
            ):
                key = key + 6
            return (
                key,
                why,
                path
                | dict(
                    aim=(x + sign * max(0.6, min(5.0, wall - 0.3)), y), terrain=self.cover(s, sign)
                ),
            )
        if self.front and t <= self.front[2]:
            direction, alt, _ = self.front
            if y < alt - 0.7:
                # A real fall is progress. Brake near a wall to keep the descent open.
                if s["rays"][side(direction)] < 0.6:
                    return 0, "descend_clear", path
                return horizontal(direction), "cross_lip", path
            return horizontal(direction), "follow_gap", path
        return super().guide(s, t, goal, path)

    def guide(self, s, t, goal, path=None):
        self.candidates = []
        if path is None:
            path = self.plan(goal)
        x, y = xy(s)
        dx = goal["x"] - x
        dy = goal["y"] - y
        if s["grounded"]:
            self.jam = self.jam + 1 if self.prevfoot and delta(self.prevfoot, (x, y)) < 0.075 else 0
            self.prevfoot = (x, y)
        if not s["grounded"] and self.impulse and t - self.impulse[2] < 80:
            d = 1 if dx > 0 else -1
            reach = s["rays"][side(d)]
            move = horizontal(d) if abs(dx) > 0.4 else 0
            if (
                dy < 0.05
                and s["vy"] < 9.0
                and abs(dx) > 3.25
                and reach > 3.5
                and s["dashReady"]
                and s["motionClip"] != "Dash"
                and d * s["facing"] > 0
            ):
                return 6 + move, "transfer_impulse", path | dict(aim=(goal["x"], goal["y"]))
            if (
                s["vy"] < 1.1
                and dy > 0.6
                and s["airJumpCount"] == 0
                and s["rays"][4] > 2
                and t - self.last_jump > 14
            ):
                self.last_jump = t
                return move + 3, "extend_impulse", path | dict(aim=(goal["x"], goal["y"]))
            return move, "follow_impulse", path | dict(aim=(goal["x"], goal["y"]))
        if s["grounded"] and dy > 1.3 and dy < 6.3 and abs(dx) > 8:
            direction = 1 if dx > 0 else -1
            # Recover laterally when repeated upward attempts have not changed region.
            if self.plateau[cell((x, y))] >= 1 or t - self.progress > 160:
                self.retrace = (direction, t + 130)
            if (
                self.retrace
                and t < self.retrace[1]
                and self.retrace[0] == direction
                and s["rays"][side(direction)] > 1.3
            ):
                return (
                    horizontal(direction),
                    "return_to_fork",
                    path | dict(aim=(x + direction * 4.0, y)),
                )
        if dy < -4.6 or (
            dy < -1.45 and (self.front or self.cover(s, 1) == "solid" and self.still >= 3)
        ):
            return self.descend(s, t, goal, path)
        if s["grounded"] and dy > -0.9:
            self.front = None
        return super().guide(s, t, goal, path)

    def record_command(self, s, t, d):
        key = d["code"]
        if s["grounded"] and (key == 96 or 3 <= key <= 5) and not self.attempt:
            p = d.get("path") or {}
            aim = (p.get("aim") or (s["footX"], s["footY"]))[:2]
            self.attempt = dict(
                t=t,
                origin=xy(s),
                expected=tuple(aim),
                cmd=key,
                direction=0 if key == 96 else (1 if key == 5 else -1 if key == 4 else 0),
                task=d["task"],
                reason=d["nav"],
                head=False,
                air=False,
                surface=self.cover(s, 1),
            )
