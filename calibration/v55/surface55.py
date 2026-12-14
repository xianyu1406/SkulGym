"""Optional post-freeze local surface observer. All coordinates relative to past or present contacts.

It cannot read a future room or trial label. The old sixteen rays remain the baseline.
"""

from common55 import *
from control55 import Controller, models
from travel55 import Travel, xy, waypoint, delta, bucket
from episode55 import Run
import math

ANGLES = [(math.cos(k * math.pi / 48), math.sin(k * math.pi / 48)) for k in range(96)]


class Surfaces(Travel):
    def __init__(self):
        super().__init__()
        self.support = {}
        self.exposure = []
        self.direction = 0
        self.launch = None
        self.walked = Counter()
        self.last_turn = -500
        self.until = 0
        self.edge_cost = Counter()
        self.block_until = {}
        self.safe = None
        self.samples = []
        self.backtracks = 0
        self.stalled_summits = {}
        self.scout = None

    def point(self, x, y, t, conf, kind):
        slot = (round(x * 2), round(y * 2))
        old = self.support.get(slot)
        if not old or old[2] <= conf:
            self.support[slot] = (x, y, conf, t, kind)

    def record(self, s, t):
        if "localSurface" not in s:
            raise RuntimeError("surface stream missing")
        x, y = xy(s)
        if s["grounded"]:
            self.point(x, y, t, 1.0, "landing")
            self.walked[(round(x), round(y))] += 1
        if t % 2:
            return
        hits = s["localSurface"]
        if len(hits) % 3:
            raise ValueError("surface frame")
        self.samples = []
        for k in range(0, len(hits), 3):
            i, dist, kind = hits[k : k + 3]
            sn, cs = ANGLES[int(i)]
            a, b = x + sn * dist / 1000, y + s["bodyHeight"] * 0.50 + cs * dist / 1000
            self.samples.append((a, b, int(kind)))
            if kind == 1 or kind == 2:
                self.point(a, b + 0.04, t, 0.83, "top")
            elif kind == -2:
                # Only the near face of a thin platform has been seen.
                self.point(a, b + 0.18, t, 0.71, "oneway")
        if len(self.support) > 450 or t % 96 == 0:
            self.support = {
                k: v for k, v in self.support.items() if t - v[3] < 1900 and abs(v[0] - x) < 34
            }
        for a in entities(s):
            if abs(a["vy"]) < 0.12 and abs(a["dy"]) > 0.7 and a["maxhp"] >= 1 and not a["stun"]:
                self.point(a["x"], a["y"], t, 0.5, "actor")

    def observe(self, s, t):
        prior = self.last_report
        super().observe(s, t)
        if not self.last_report or self.last_report is prior:
            return
        hit = self.last_report
        if hit["method"] in ("platform", "lift", "survey", "return_to_step"):
            slot = (bucket(hit["from"]), bucket(hit["aim"]))
            missed = (
                abs(hit["actual"][1] - hit["aim"][1]) > 1.05
                and hit["actual"][1] <= hit["from"][1] + 0.65
            )
            if missed or hit["failed"]:
                if hit["method"] == "survey" and hit["actual"][1] < hit["from"][1] - 0.45:
                    self.stalled_summits[bucket(hit["from"])] = t + 490
                    # Passing under an overhang may be necessary. Stop feeding the same
                    # staging tile back into the search after a failed leap off it.
                    self.scout = (
                        1 if hit["actual"][0] > hit["from"][0] else -1,
                        t + 170,
                        hit["actual"][1],
                    )
                self.edge_cost[slot] += 1
                self.block_until[slot] = t + min(450, 110 * self.edge_cost[slot])
                if self.edge_cost[slot] >= 2:
                    self.backtracks += 1
            hit.update(predicted_miss=missed, edge_visits=self.edge_cost[slot])
        self.launch = None

    def find(self, s, t, goal):
        x, y = xy(s)
        dx = goal["x"] - x
        rise = goal["y"] - y
        ceiling = s["rays"][4] + s["bodyHeight"] * 0.5
        best = None
        # Look one edge beyond the first landing. A smaller step can be crucial if it
        # makes the next rise physically reachable. Expire silhouettes of moving actors.
        higher = [
            (a, b)
            for a, b, c, stamp, kind in self.support.values()
            if c >= 0.7 and b - y > 4.64 and b - y < 9.2 and t - stamp < 640
        ]
        # Repeatedly group local visible support samples. A corner or a single endpoint
        # is weak evidence. Solid overhangs invalidate vertical connections.
        for a, b, c, when, kind in self.support.values():
            lift = b - y
            if self.stalled_summits.get(bucket((a, b)), 0) > t or (
                kind == "actor" and t - when > 70
            ):
                continue
            if not 0.28 < lift < 4.68 or abs(a - x) > 12 or lift > rise + 1.9:
                continue
            relay = any(1.2 < h - b < 4.66 and abs(u - a) < 4.2 for u, h in higher)
            if rise > 4.62 and 1.8 < goal["y"] - b < 4.63 and abs(a - x) < 3.8 and c > 0.6:
                relay = True
            if lift < 0.76 and (not relay or abs(x - a) < 0.36):
                continue
            edge = (bucket((x, y)), bucket((a, b)))
            if self.block_until.get(edge, -1) > t:
                continue
            side = 0 if a >= x else 8
            wall = s["rays"][side]
            if abs(a - x) > wall + 0.1 and wall > 4.6:
                continue
            if lift + 0.78 > ceiling and abs(a - x) < 1.4:
                continue
            cost = abs(a - x) * 0.32 + abs(goal["x"] - a) * 0.70 + abs(b - goal["y"]) * 1.32
            cost += (
                min(4, self.walked[round(a), round(b)] * 0.018)
                + 2.7 * (1 - c)
                + 3.1 * self.edge_cost[edge]
            )
            if wall < abs(a - x) - 0.13:
                cost += 2.2
            if lift > 3.5 and abs(a - x) > 3.4:
                cost += 1.0
            if relay and rise > 4.6:
                cost -= 3.5
                kind = "relay"
            if best is None or cost < best[0]:
                best = (cost, (a, b), kind)
        return best

    def climb(self, s, t, goal, path):
        here = xy(s)
        x, y = here
        dx, dy = goal["x"] - x, goal["y"] - y
        sign = 1 if dx >= 0 else -1
        fly = t - self.jump_tick
        if not s["grounded"]:
            if self.launch is None or fly > 98:
                return None
            aim, method, solid = self.launch
            a, b = aim
            descent = s["vy"] < -0.1
            # Correct a speculative hop using current downward rays while descending.
            if descent and method == "survey":
                options = [
                    (abs(q[0] - x) + 0.2 * abs(q[0] - goal["x"]), q[:2])
                    for q in self.samples
                    if q[2] in (1, 2)
                    and self.takeoff
                    and self.takeoff["from"][1] + 0.7 < q[1] <= y + 0.05
                ]
                if options:
                    a, b = min(options)[1]
            if solid is not None and y < solid + 0.14 and not descent:
                a = x
            move = (2 if a > x else 1) if abs(a - x) > 0.16 else 0
            if (
                18 <= fly <= 29
                and s["airJumpCount"] == 0
                and self.obstacle
                and s["motionClip"] != "Dash"
            ):
                self.last_jump = t
                return move + 3, "rise_again", path | dict(method=method, aim=aim)
            if (
                descent
                and y > b - 0.5
                and abs(a - x) > 3.2
                and s["dashReady"]
                and s["facing"] * (a - x) > 0
                and s["rays"][0 if a > x else 8] > 3.1
            ):
                return move + 6, "cross_air", path | dict(method=method, aim=aim)
            return move, "steer_landing", path | dict(method=method, aim=aim)
        if dy < 2.2 or s["motionClip"] == "Dash":
            return None
        ceiling = s["rays"][4] + s["bodyHeight"] * 0.5
        if self.safe and (t >= self.until or abs(y - self.safe[1]) > 1.4):
            self.safe = None
        step = self.find(s, t, goal)
        target = (goal["x"], goal["y"])
        aim = target
        method = "lift"
        hazardous = any(
            t - u < 860 and abs(x - a) < 2 and y + 0.5 < b < y + 5 for a, b, u in self.exposure
        )
        if hazardous and ceiling > 4.8:
            # Use a side foothold to bypass a previously observed overhead hit.
            rises = [
                (a, b)
                for a, b, c, stamp, k in self.support.values()
                if 0.25 < b - y < 4.68
                and c > 0.68
                and 0.52 < abs(a - x) < 4.3
                and self.block_until.get((bucket(here), bucket((a, b))), 0) <= t
                and not any(
                    abs(a - u) < 1.8 and v > b - 1.0 and t - time < 860
                    for u, v, time in self.exposure
                )
            ]
            if rises:
                step = (-10.0, max(rises, key=lambda q: q[1] - 0.20 * abs(q[0] - x)), "relief")
                self.safe = None
        if (
            dy > 5
            and not self.scout
            and sum(
                abs(x - a) < 4 and abs(y - b) < 1.3 and t - u < 540 for a, b, u in self.exposure
            )
            >= 2
        ):
            lateral = max((s["rays"][i], d) for i, d in ((0, 1), (8, -1)))[1]
            self.scout = (lateral, t + 148, y)
        if self.scout:
            toward, until, baseline = self.scout
            forward_gap = s["rays"][0 if toward > 0 else 8]
            if t >= until or forward_gap < 1 or abs(y - baseline) > 0.85 or dy <= 4.65:
                self.scout = None
            elif step is None or (step[1][0] - x) * toward < -0.4:
                return (
                    (2 if toward > 0 else 1),
                    "sweep_floor",
                    path | dict(method="expand", aim=(x + toward * 2.3, y)),
                )
        if (
            step
            and step[2] not in ("relay", "relief")
            and not (dy > 3.6 and step[1][1] - y > 2.1 and abs(step[1][0] - x) < 8)
            and abs(dx) > 3.5
            and (step[1][0] - x) * sign < -0.5
            and s["rays"][0 if sign > 0 else 8] > 2.3
        ):
            step = None
        if step and (
            step[2] == "relief"
            or dy > 4.62
            or (dy > 3.6 and step[1][1] - y > 2.1 and abs(dx) > 6 and abs(step[1][0] - x) < 6)
            or (step[1][0] - x) * sign > 0.5
            and step[1][1] > y + 1.4
            and abs(dx) > 5
        ):
            aim = step[1]
            method = "platform"
        forward = s["rays"][0 if sign == 1 else 8]
        blocked_above = ceiling < min(5.25, max(2.4, aim[1] - y + 0.84))
        # In a covered corridor, walk out from below a slab before attempting another rise.
        if blocked_above:
            if (
                not self.direction
                or t - self.last_turn > 156
                or s["rays"][0 if self.direction > 0 else 8] < 0.5
            ):
                free = [(s["rays"][0 if d == 1 else 8], d) for d in (sign, -sign)]
                span, d = max(free)
                self.direction = d
                self.last_turn = t
            toward = self.direction
            self.safe = (x, y, y + ceiling)
            self.until = t + 92
            if s["rays"][0 if toward > 0 else 8] > 0.5:
                return (
                    (2 if toward > 0 else 1),
                    "seek_sky",
                    path | dict(method="open_edge", aim=(x + toward * 2.2, y)),
                )
            return None
        if self.safe and abs(self.safe[0] - x) < 0.52:
            if s["rays"][0 if self.direction > 0 else 8] > 0.65:
                return (
                    (2 if self.direction > 0 else 1),
                    "clear_headroom",
                    path
                    | dict(method="clear_ceiling", aim=(self.safe[0] + self.direction * 0.58, y)),
                )
        roof = None
        if self.safe:
            wall = self.safe
            roof = wall[2]
            self.safe = None
            if (sign != self.direction or (not step and dy > 4.5)) and not (
                step and step[2] == "relay" and abs(step[1][0] - x) < 7
            ):
                aim = (wall[0] - self.direction * 1.8, min(target[1], y + 4.2))
                method = "survey"
        if aim == target and dy > 4.62:
            if forward > 2.15 and abs(dx) > 3.0 and self.still < 5:
                return (
                    (2 if sign > 0 else 1),
                    "find_step",
                    path | dict(method="follow_floor", aim=target),
                )
            # Scan a new local arc; search across the level rather than retry the same cell.
            options = [d for d in (sign, -sign) if s["rays"][0 if d > 0 else 8] > 1.45]
            if not options:
                return None
            axis = min(
                options, key=lambda d: self.walked[round(x + 2 * d), round(y)] + int(d != sign) * 3
            )
            aim = (x + axis * 3.6, y + 3.45)
            method = "survey"
        # Preserve high launch sites. Walking toward a higher destination while
        # directly below its overhang can discard the last reachable step.
        if aim == target and 3.5 < dy <= 4.62 and ceiling > 5.25:
            edge = [
                h
                for u, h, k in self.samples
                if k == -1 and 0 < (u - x) * sign < 3.5 and 0.9 < h - y < 4.6
            ]
            if edge:
                roof = max(edge)
                method = "lip"
                aim = (x + sign * min(abs(dx), 3.2), target[1])
        side = 1 if aim[0] > x else -1
        dist = abs(aim[0] - x)
        if (
            roof is None
            and dist > 3.25
            and s["rays"][0 if side > 0 else 8] > 1.0
            and self.still < 5
        ):
            return (2 if side > 0 else 1), "launch_position", path | dict(method=method, aim=aim)
        if t - self.last_jump <= 12 or s["motionClip"] in ("JumpAttack", "AttackA", "AttackB"):
            return 0, "wait_release", path | dict(method=method, aim=aim)
        move = (2 if side > 0 else 1) if dist > 0.20 else 0
        self.jump_tick = self.last_jump = t
        self.obstacle = aim[1] - y > 1.8 or dist > 3.1
        self.landing = aim
        self.launch = (aim, method, roof)
        self.takeoff = dict(
            t=t,
            **{"from": here, "to": target},
            aim=aim,
            method=method,
            nav="rise",
            rays=tuple(round(s["rays"][k], 1) for k in (0, 2, 4, 6, 8)),
        )
        return (
            3 + (move if roof is None else 0),
            "rise",
            path | dict(method=method, aim=aim, points=[aim, target]),
        )

    def guide(self, s, t, goal, path=None):
        if path is None:
            path = self.plan(goal)
        offer = self.climb(s, t, goal, path)
        if offer:
            return offer
        return super().guide(s, t, goal, path)

    def cancel(self, t):
        if self.takeoff and self.takeoff["t"] == t:
            self.launch = None
        super().cancel(t)


class SpatialController(Controller):
    def reset_area(self):
        super().reset_area()
        self.route = Surfaces()

    def tick(self, old, s, t):
        result = super().tick(old, s, t)
        self.route.exposure = self.danger_sites
        return result

    def observe(self, s, t):
        self.route.record(s, t)
        super().observe(s, t)


class SpatialRun(Run):
    def __init__(self, arm, s, need=1, limit=3800, nets=None):
        super().__init__(arm, s, need, limit, nets)
        self.c = SpatialController(arm, self.c.nets)
        self.c.observe(s, 0)
