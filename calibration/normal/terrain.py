"""Directed, observation-only navigation graph. No absolute layout or enemy tables."""

from basech import *
from surface55 import ANGLES
from typing import NamedTuple
import heapq


def clamp(v, lo, hi):
    return min(hi, max(lo, v))


def sign(z):
    return 1 if z >= 0 else -1


def side(d):
    return 0 if d > 0 else 8


def axis(z, eps=0.12):
    return 2 if z > eps else 1 if z < -eps else 0


def dist(x, l, r):
    return max(0, l - x, x - r)


class Deck(NamedTuple):
    left: float
    right: float
    y: float
    kind: int

    def inside(self, x, g=0):
        return self.left - g <= x <= self.right + g

    def dx(self, x):
        return dist(x, self.left, self.right)

    def secure(self, x, pad=0.82):
        a = min(pad, (self.right - self.left) * 0.5)
        return clamp(x, self.left + a, self.right - a)

    def span(self):
        return self.right - self.left

    def edge(self, d):
        return self.right if d > 0 else self.left

    def center(self):
        return (self.right + self.left) / 2

    def tag(self, x):
        return (round(x / 1.2), round(self.y * 3))


class Link(NamedTuple):
    src: Deck
    dst: Deck
    mode: str
    depart: float
    target: float
    cost: float
    risk: float
    uncertainty: float

    def key(self):
        return (
            self.src.tag(self.depart),
            self.mode,
            round(self.dst.y * 3),
            sign(self.target - self.depart),
        )

    def row(self):
        return dict(
            mode=self.mode,
            source=self.src,
            landing=self.dst,
            takeoff=round(self.depart, 2),
            at=round(self.target, 2),
            eta=round(self.cost, 2),
            risk=round(self.risk, 2),
            uncertainty=self.uncertainty,
        )


def spans(points, eps=0.86):
    start = prev = None
    for x in sorted(points):
        if prev is None or x - prev > eps:
            if prev is not None:
                yield start, prev
            start = x
        prev = x
    if prev is not None:
        yield start, prev


class Graph:
    def __init__(self):
        self.samples = defaultdict(set)
        self.wall = defaultdict(set)
        self.roof = defaultdict(set)
        self.confirmed = defaultdict(set)
        self.seen = Counter()
        self.seen_tick = {}
        self.edge_errors = Counter()
        self.ban = {}
        self.steps = Counter()
        self.crossings = []
        self.pads = []
        self.grounded = None
        self.last_expand = 0
        self.last_air = None
        self.touch = None
        self.air_since = None
        self.rise = None
        self.rebuild = True
        self.platforms = []
        self.current = None
        self.risk = []
        self.air_jump = False
        self.pending = None
        self.route_record = None
        self.safe = []
        self.last_contact = -1000
        self.spots = []
        self.failure_t = 0
        self.walklo = None
        self.walkhi = None
        self.remember = {}
        self.last_move = 0
        self.last_x = None
        self.sequence = []
        self.traces = []
        self.pulse = 0
        self.continuation = []
        self.observed_ticks = 0

    def trace(self, s, t):
        x, y = s["footX"], s["footY"]
        if not t % 4 or (s["grounded"] and self.air_since is not None):
            it = iter(s["localSurface"])
            cx = x
            cy = y + s["bodyHeight"] * 0.5
            for i, m, k in zip(it, it, it):
                c, w = ANGLES[int(i)]
                a = cx + c * m * 0.001
                b = cy + w * m * 0.001
                if k in (1, 2, -2):
                    # A thin one-way deck presents a distinct bottom. The top plus
                    # measured body clearance gives an estimate of foot height.
                    h = round((b + (0.06 if k == -2 else 0.03)) * 10)
                    bins = self.samples[h, int(abs(k))]
                    slot = round(a * 10)
                    if slot not in bins:
                        bins.add(slot)
                        self.rebuild = True
                elif k == 0:
                    self.wall[round(a * 10)].add(round(b * 10))
                elif k == -1:
                    self.roof[round(b * 10)].add(round(a * 10))
        if self.pending:
            self.pending["ceiling"] |= bool(s["ceiling"])
            self.pending["air"] |= not s["grounded"]
            self.pending["apex"] = max(y, self.pending["apex"])
            self.pending["double"] |= s["airJumpCount"] > 0
            self.pending["dash"] |= s["motionClip"] == "Dash"
        if not s["grounded"]:
            if self.air_since is None:
                self.air_since = t
            if s["vy"] > 16:
                if not self.rise and self.grounded:
                    self.pads.append(self.grounded)
                self.rise = (x, y, t)
            return
        self.rise = None
        h = round(y * 10)
        region = round(x / 1.25), round(y * 2)
        if not self.seen[region]:
            if (
                self.walklo is None
                or x < self.walklo - 0.5
                or x > self.walkhi + 0.5
                or not any(k[1] == region[1] for k in self.seen)
            ):
                self.last_expand = t
            self.walklo = x if self.walklo is None else min(self.walklo, x)
            self.walkhi = x if self.walkhi is None else max(self.walkhi, x)
        self.seen[region] += 1
        self.seen_tick[region] = t
        if self.air_since is not None:
            if self.grounded:
                self.crossings.append((self.grounded, (x, y), self.air_since, t))
            self.touch = t
            self.air_since = None
        self.grounded = (x, y)
        if self.last_x is None or abs(x - self.last_x) > 0.48:
            self.last_move = t
            self.last_x = x
        if t - self.last_contact > 26 and (
            not self.safe or abs(self.safe[-1][0] - x) > 0.3 or abs(self.safe[-1][1] - y) > 0.25
        ):
            self.safe.append((x, y, t))
            self.safe = self.safe[-130:]
        if self.pending and (self.pending["air"] or t - self.pending["t"] >= 32):
            self.arrive(s, t)

    def start(self, s, t, e, goal):
        if self.pending:
            return
        x, y = s["footX"], s["footY"]
        self.pending = dict(
            edge=e,
            uid=goal.get("uid"),
            t=t,
            x=x,
            y=y,
            air=False,
            ceiling=False,
            double=False,
            dash=False,
            apex=y,
            hp=s["hp"],
        )

    def arrive(self, s, t):
        p = self.pending
        self.pending = None
        if not p:
            return
        e = p["edge"]
        key = e.key()
        x, y = s["footX"], s["footY"]
        good = abs(y - e.dst.y) < 0.34 and e.dst.inside(x, 0.55)
        if not good:
            self.edge_errors[key] += 1
            if self.edge_errors[key] >= 2:
                self.ban[key] = t + min(470, 86 * self.edge_errors[key])
            self.failure_t = t
        else:
            self.steps[key] += 1
        info = {k: v for k, v in p.items() if k != "edge"}
        self.route_record = (
            info
            | e.row()
            | dict(actual=(x, y), reached=good, failures=self.edge_errors[key], tick=t)
        )

    def update(self, s, t):
        x, y = s["footX"], s["footY"]
        if self.rebuild or not self.platforms:
            nodes = []
            for (h, k), xs in self.samples.items():
                # Rays intersect first visible surface only. Peripheral singleton
                # samples cannot alone certify an entire platform.
                for a, b in spans(xs, 8):
                    if b - a < 2:
                        continue
                    nodes.append(Deck(a / 10, b / 10, h / 10, k))
            self.platforms = []
            for n in nodes:
                # A secondary, narrow surface sitting over a larger top can be
                # a launcher. Validate by the actual subsequent vertical impulse.
                paired = (
                    n.kind == 2
                    and n.span() < 2.12
                    and any(0.30 < n.y - m.y < 0.56 and m.inside(n.center(), 0.9) for m in nodes)
                )
                pad = paired or any(abs(n.y - b) < 0.18 and n.inside(a, 0.35) for a, b in self.pads)
                self.platforms.append(n._replace(kind=4) if pad else n)
            self.platforms.sort(key=lambda p: (p.y, p.left, p.kind))
            self.rebuild = False
        nodes = self.platforms[:]
        if s["grounded"]:
            self.current = self.find(x, y, 0.28, 0.45)
            if self.current is None:
                self.current = Deck(x - 0.27, x + 0.27, y, 0)
                nodes.append(self.current)
        self.nodes = nodes
        self.traces = []
        self.sequence = []

    def find(self, x, y, lim=0.38, offset=0.54):
        return min(
            (p for p in self.platforms if abs(p.y - y) < lim and p.inside(x, offset)),
            key=lambda p: p.dx(x) + abs(p.y - y) + 0.05 / (0.3 + p.span()),
            default=None,
        )

    def headroom(self, x, y):
        return min(
            (
                h * 0.1 - y
                for h, pts in self.roof.items()
                if h * 0.1 > y + 0.68 and any(round(x * 10) + a in pts for a in range(-4, 5))
            ),
            default=99.0,
        )

    def blocked(self, x, y, side):
        # A known vertical face just beyond the lower foot cannot be walked through.
        return any(
            (a / 10 - x) * side >= -0.16
            and (a / 10 - x) * side < 0.54
            and any(y + 0.12 < q * 0.1 < y + 0.86 for q in pts)
            for a, pts in self.wall.items()
        )

    def price(self, x, y, t):
        cost = 0.0
        for px, py, j, hp, channel in self.risk:
            if t - j > 1800 or abs(py - y) > 0.72:
                continue
            proximity = max(0, 1 - abs(x - px) / 5)
            if abs(x - px) < 1.25:
                proximity = 1.0
            score = hp * proximity * (1 - (t - j) / 1950)
            if any(abs(x - a) < 0.42 and abs(y - b) < 0.31 and k > j for a, b, k in self.safe):
                score *= 0.18
            cost = max(cost, score)
        return cost

    def contact(self, b, s, t, a, seen):
        for z in a["contacts"]:
            if not z["damage"]:
                continue
            self.last_contact = t
            if z["uid"] not in seen:
                x, y = s["footX"], s["footY"]
                if b["vy"] < 0 and not b["grounded"]:
                    g = s["rays"][12]
                    if 0 < g < 1.67:
                        y += s["bodyHeight"] * 0.5 - g + 0.03
                self.risk.append((x, y, t, z["damage"], z["channel"]))
                self.risk = self.risk[-32:]

    def edge(self, n, m, x, t):
        dy = m.y - n.y
        boost = n.kind == 4
        if dy > (9.49 if boost else 4.69) or dy < -18:
            return
        gap = max(0, n.left - m.right, m.left - n.right)
        if gap > 9.2 or m.kind == 4 and n.kind != 4 and not (0.18 < dy < 4.2):
            return
        dest = m.secure(x, 1.16)
        d = sign(dest - x)
        dep = n.secure(dest, 0.5)
        pol = sign(dest - dep)
        unc = 0.24
        if gap > 0.45:
            # Reject a jump across a previously observed high wall. Do not
            # mistake an overhead roof with a passage beneath for a full wall.
            lo, hi = sorted((n.edge(pol), m.edge(-pol)))
            for q in self.nodes:
                near = q.edge(-pol)
                if (
                    q.kind == 1
                    and q.y > n.y + (9.49 if boost else 4.69)
                    and lo - 0.14 <= near <= hi + 0.14
                ):
                    side_hits = self.wall.get(round(near * 10), ())
                    if any(n.y + 0.12 < 0.1 * v < n.y + 2.55 for v in side_hits):
                        return
        if -4.5 < dy < -0.21 and 0.95 < gap < 6.52 and not boost:
            mode = "bridge"
            dep = n.secure(dest, 0.5)
            unc = 0.51
        elif abs(dy) < 0.21:
            if gap < 0.81:
                mode = "walk"
                unc = 0.1
            else:
                mode = "bridge"
                if gap > 6.5:
                    return
        elif dy > 0.15:
            mode = "bounce" if boost else "pad" if m.kind == 4 else "rise"
            if m.kind == 4:
                dest = m.center()
                dep = n.secure(dest, 0.3)
            elif m.kind == 2:
                dep = n.secure(dest, 0.42)
            elif boost:
                dep = n.center()
            elif n.inside(dest, 0.1):
                # Approach a solid shelf from an exposed side, never jump through it.
                picks = [a for a in (m.left - 0.60, m.right + 0.60) if n.inside(a, 0.18)]
                if not picks:
                    return
                dep = min(picks, key=lambda u: abs(u - x))
                dest = m.secure(dep, 1.08)
            if self.headroom(dep, n.y) < dy + 0.58 and not boost:
                return
            if gap > max(2.7, 6.65 - dy * 0.43) and not boost:
                return
        else:
            if n.kind == 2 and min(n.right, m.right) > max(n.left, m.left) + 0.19:
                mode = "drop"
                a = max(n.left, m.left)
                b = min(n.right, m.right)
                dep = clamp(x, a + min(0.48, (b - a) * 0.45), b - min(0.48, (b - a) * 0.45))
                dest = m.secure(dep, 0.78)
            else:
                choices = []
                for k in (-1, 1):
                    ab = n.edge(k) + 0.48 * k
                    if m.dx(ab) > 2.85 or self.blocked(n.edge(k), n.y, k):
                        continue
                    if not m.inside(ab, 1.0) and k * (m.center() - ab) < 0:
                        continue
                    choices.append((abs(ab - x) + 1.6 * m.dx(ab), k, ab))
                if not choices:
                    return
                _, pol, dep = min(choices)
                mode = "fall"
                dest = m.secure(dep + pol * 0.8, 1.08)
                if not m.inside(dep, 0.27):
                    unc = 0.55
            # Another deck interrupts the predicted descent.
            if any(
                q not in (m, n) and m.y + 0.22 < q.y < n.y - 0.28 and q.inside(dep, -0.12)
                for q in self.nodes
            ):
                return
        if gap > 0.49 and mode == "bridge":
            from passage import intersects

            if intersects(self, n, m):
                return
        if abs(dep - dest) > 8.9:
            return
        v = self.price(dest, m.y, t)
        if mode == "fall" and m.y < n.y - 0.7:
            # Prefer the higher continuation when a drop enters an enclosed trough.
            if m.kind == 1 and any(
                q.y > m.y + 0.6
                and q.y >= n.y - 0.5
                and q.dx(m.center()) < m.span() * 0.6 + 1.5
                and q != n
                for q in self.nodes
            ):
                v += 4.5
        if mode == "bridge" and any(
            q.y > m.y + 0.15 and q.inside((dep + dest) * 0.5) and q.y < n.y + 2.8
            for q in self.nodes
        ):
            unc += 0.30
        length = abs(dep - x) + abs(dep - dest)
        effort = 8 if mode == "walk" else 22 if mode in ("drop", "fall") else 32 + max(dy, 0) * 3.5
        cost = effort + length * 9 + unc * 12
        e = Link(n, m, mode, dep, dest, cost, v, unc)
        key = e.key()
        penalty = 310 if self.ban.get(key, 0) > t else min(90, self.edge_errors[key] * 20)
        return e._replace(cost=max(5, cost + penalty - 6 * bool(self.steps[key])))

    def search(self, x, t):
        # Dijkstra over directed edges. Costs include estimated execution time
        # and a separate risk term. A reachable actor outranks a geometric guess.
        src = self.current
        if not src:
            return {}
        serial = 0
        Q = [(0, serial, src, x, ())]
        done = {}
        best = {src: 0}
        while Q and len(done) < 30:
            cost, _, n, px, path = heapq.heappop(Q)
            if n in done:
                continue
            done[n] = (cost, px, path)
            if len(path) >= 7:
                continue
            for m in self.nodes:
                if m in done or m == n:
                    continue
                e = self.edge(n, m, px, t)
                if not e:
                    continue
                new = cost + e.cost + e.risk * 8
                if n == src:
                    self.traces.append(e)
                if new >= best.get(m, math.inf):
                    continue
                best[m] = new
                serial += 1
                heapq.heappush(Q, (new, serial, m, e.target, path + (e,)))
        return done
