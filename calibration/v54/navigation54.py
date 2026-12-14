"""Local, evidence-weighted graph. Only current rays, observed actors and past standing points."""

from common54 import *
import heapq

MOTION = read(ROOT / "configs/v2/motion.json")
WALK = (MOTION["speed"] + MOTION["speed_sub"] / 1000) / 1000
G = (MOTION["gravity"] + MOTION["gravity_sub"] / 1000) / 1000
V = (MOTION["jump"] + MOTION["jump_sub"] / 1000) / 1000
DOUBLE = round(V / G)
PATHS = {}
for jump in (1, 2):
    y = 0.0
    v = V
    arc = []
    for j in range(130):
        if jump == 2 and j == DOUBLE:
            v = V
        v -= G
        y += v
        arc.append(round(y, 5))
    PATHS[jump] = arc


def jump_cost(dy):
    for k in [1, 2]:
        ys = PATHS[k]
        if dy > max(ys) + 0.02:
            continue
        return next(((i + 1, k) for i in range(len(ys) - 1) if ys[i] >= dy > ys[i + 1]), (98, k))
    return None


def gates(s):
    return [
        dict(
            x=s["x"] + v[0],
            y=s["y"] + v[1],
            dx=v[0],
            dy=v[1],
            interactive=bool(v[2]),
            active=bool(v[3]),
            popup=bool(v[4]),
        )
        for j, name in enumerate(s["objectNames"])
        for v in [s["objects"][6 * j : 6 * j + 6]]
        if v and v[5]
    ]


class LocalGraph:
    def __init__(self):
        self.stands = {}
        self.jump_tick = -1000
        self.last_up = -1000
        self.last_jump = -1000
        self.px = None
        self.still = 0
        self.obstacle = False
        self.landing = None
        self.last_drop = -999

    def sample(self, s, t):
        x, y = s["footX"], s["footY"]
        if s["grounded"]:
            self.stands[round(x * 2), round(y * 2)] = (x, y, 0.98)
            if self.px is not None and abs(x - self.px) < 0.04:
                self.still += 1
            else:
                self.still = 0
        self.px = x
        self.rays = s["rays"]
        self.x = x
        self.y = y
        self.ceiling = s["rays"][4] - 0.43
        self.nodes = [(x, y, 1.0)]
        for a, b, c in self.stands.values():
            if (
                abs(b - y) > 0.6
                and abs(a - x) < 15
                and (not any(abs(a - e) < 1.75 and abs(b - h) < 0.5 for e, h, _ in self.nodes))
            ):
                self.nodes.append((a, b, c))
        # Downward ray endpoints supply additional stand candidates. Confidence
        # is lower than an observed touchdown. No collider normals are assumed.
        for k in range(9, 16):
            if self.rays[k] >= 15.999:
                continue
            a = x + math.cos(k * math.pi / 8) * self.rays[k]
            b = y + s["bodyHeight"] * 0.5 + math.sin(k * math.pi / 8) * self.rays[k]
            if abs(b - y) > 0.70 and not any(
                abs(a - e) < 0.85 and abs(b - h) < 0.45 for e, h, _ in self.nodes
            ):
                self.nodes.append((a, b, 0.68))
        for a in entities(s):
            if abs(a["dy"]) < 0.5 or abs(a["dx"]) > 15 or abs(a["vy"]) > 2:
                continue
            if not any(abs(a["x"] - e) < 1.75 and abs(a["y"] - h) < 0.5 for e, h, _ in self.nodes):
                self.nodes.append((a["x"], a["y"], 0.62))
        self.nodes = self.nodes[:16]
        self.s = s

    def edge(self, src, dst, start=False):
        x, y, c = src
        a, b, p = dst
        dist = abs(a - x)
        dy = b - y
        sign = 1 if a > x else -1
        blocked = start and self.rays[0 if sign == 1 else 8] < dist - 0.27
        horizontal = dist / WALK
        if abs(dy) < 0.50 and not blocked:
            return horizontal + 0.5, "walk", 0.0, p
        if dy < -0.5:
            return max(horizontal, math.sqrt(-2 * dy / G)) + 6, "drop", 0.14, p
        if start and self.ceiling < 0.55 and dy > 1.8 and dist < 1:
            return None
        cost = jump_cost(max(dy, 2.7 if blocked else 0.5))
        if not cost:
            return None
        fly, k = cost
        if dy > 0 and dist > 18:
            return None
        risk = 0.12 * k + 0.08 * blocked + 0.10 * (1 - p)
        return max(fly, horizontal) + 4 + 8 * (1 - p), "double" if k == 2 else "jump", risk, p

    def plan(self, obj):
        target = (obj["x"], obj["y"], 0.92 if abs(obj["dy"]) < 0.35 else 0.65)
        nodes = self.nodes + [target]
        last = len(nodes) - 1
        side = 0 if obj["dx"] >= 0 else 8
        direct = self.edge(nodes[0], target, True)
        if direct and direct[1] == "walk":
            return dict(
                cost=-1.0,
                move="walk",
                risk=0.0,
                confidence=0.98,
                points=[target],
                wall=self.rays[side],
            )
        q = [(0.0, 0, [], 0.0)]
        visited = set()
        while q:
            cost, u, trail, risk = heapq.heappop(q)
            if u in visited:
                continue
            visited.add(u)
            if u == last:
                return dict(
                    cost=max(0, cost - 10),
                    move=trail[0][1],
                    risk=min(0.90, risk),
                    confidence=min(nodes[b][2] for b, _ in trail),
                    points=[nodes[b] for b, _ in trail],
                    wall=self.rays[side],
                )
            for j in range(1, len(nodes)):
                if j in visited:
                    continue
                edge = self.edge(nodes[u], nodes[j], u == 0)
                if edge:
                    ticks, action, danger, _ = edge
                    heapq.heappush(q, (cost + ticks, j, trail + [(j, action)], risk + danger))
        return dict(
            cost=360.0,
            move="unresolved",
            risk=0.82,
            confidence=0.15,
            points=[target],
            wall=self.rays[side],
        )

    def navigate(self, s, t, goal, path, explore=False):
        x, y = s["footX"], s["footY"]
        target = path["points"][0]
        dx = target[0] - x
        dy = target[1] - y
        if abs(goal["dy"]) < 4.78 and len(path["points"]) > 1 and abs(dx) < 0.65:
            dx = goal["x"] - x
            dy = goal["y"] - y
        d = 2 if dx > 0 else 1
        r = s["rays"][0 if d == 2 else 8]
        wall = r < min(2.8, abs(dx) - 0.15)
        high = dy > 0.65
        move = d if abs(dx) > 0.35 else 0
        if not s["grounded"]:
            elapsed = t - self.jump_tick
            # In flight the goal may switch layers relative to the player. Keep the
            # original jump height and landing objective until observed touchdown.
            if self.landing and 0 < elapsed < 90:
                aim = self.landing
                dx = aim[0] - x
                dy = aim[1] - y
                d = 2 if dx > 0 else 1
                move = d if abs(dx) > 0.38 else 0
                if self.obstacle and elapsed >= 20 and s["airJumpCount"] == 0 and elapsed <= 32:
                    self.last_jump = t
                    return 3 + move, "second_jump"
                if (
                    elapsed >= 35
                    and dy < 1.3
                    and abs(dx) > 3.9
                    and s["dashReady"]
                    and (dx * s["facing"] > 0)
                    and s["motionClip"] != "Dash"
                    and r > 2.2
                ):
                    return d + 6, "air_dash"
            if (
                abs(goal["dy"]) < 1.04
                and abs(goal["dx"]) < 1.35
                and goal.get("kind") != "gate"
                and s["motionClip"] != "Dash"
            ):
                return (11 if goal["dx"] > 0 else 10), "air_attack"
            return move, "air_adjust"
        if s["motionClip"] == "Dash":
            return 0, "landing_dash"
        if dy < -0.9 and abs(dx) < 1.4 and t - self.last_drop >= 34:
            self.last_drop = t
            return 96, "drop_request"
        if (
            high and abs(dx) < 4.45 or wall or self.still >= 4 and abs(dx) > 1.8
        ) and t - self.last_jump > 16:
            self.jump_tick = self.last_jump = t
            self.obstacle = wall or dy > 2.15 or self.still >= 4
            self.landing = (target[0], target[1])
            if wall and abs(dx) > 6:
                self.landing = (x + (1 if d == 2 else -1) * 5, target[1])
            return 3 + move, "jump"
        if dy < -0.9 and abs(dx) < 0.5:
            return (2 if self.still < 4 else 1), "edge_probe"
        return move, "approach"
