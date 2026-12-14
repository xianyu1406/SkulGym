"""Recovery after a recurrent transition with no physical or combat advance.
The exploration objective uses footprints of *actual* completed landings.
It is an experimental adjunct; it does not change an already frozen actor.
"""

from terrain import *
from collections import deque


def projected(p, goal):
    return p.dx(goal["x"]) + abs(goal["y"] - p.y) * 0.78


def dx_limit(s, dx):
    return max(0.0, s["rays"][side(sign(dx))] - 0.33)


def same_level(a, b):
    return abs(a - b) < 0.34


def along(x, y, z):
    return min(x, y) <= z <= max(x, y)


def next_region(x, y, graph):
    return graph.find(x, y, 0.36, 0.45) or Deck(x - 0.2, x + 0.2, y, 0)


class Recurrence:
    """Maintain an option only until new evidence, touchdown or loss of support."""

    def __init__(self):
        self.travel = deque(maxlen=80)
        self.last_seen = 0
        self.last_progress = None
        self.last_good = None
        self.crossed = deque(maxlen=14)
        self.forgot = set()
        self.fail = Counter()
        self.in_use = None
        self.events = []
        self.cool = 0
        self.changes = 0
        self.time_in_air = 0
        self.proposal = None
        self.assessment = None
        self.novel = 0
        self.episodes = 0

    def observe(self, s, t, g, event):
        if self.last_progress is None:
            self.last_progress = t
        if event.get("dealt") or event.get("deaths"):
            self.last_progress = t
            self.in_use = None
            self.crossed.clear()
            self.travel.clear()
        if not s["grounded"]:
            self.time_in_air += 1
            return
        x = s["footX"]
        y = s["footY"]
        if self.time_in_air > 5 and self.last_good:
            self.crossed.append((self.last_good, (x, y), t))
        self.time_in_air = 0
        self.last_good = (x, y)
        # Quantized cell boundaries alone cannot refresh progress.
        if not any(abs(a - x) < 1.20 and abs(b - y) < 0.5 for a, b in self.forgot):
            self.forgot.add((x, y))
            self.last_progress = t
            self.novel += 1
        if t % 4 == 0:
            self.travel.append((x, y, t))
        if self.in_use:
            e, when, _ = self.in_use
            if (
                t > when + 8
                and same_level(y, e.dst.y)
                and e.dst.inside(x, 0.3)
                and abs(x - e.target) < 1.1
            ):
                self.events.append((when, t, "reached", e.row()))
                self.in_use = None
                self.cool = t + 22
            elif t > when + 170:
                self.fail[e.key()] += 1
                self.in_use = None
                self.cool = t + 30

    def recurrent(self, g, x, y, t):
        age = t - (self.last_progress if self.last_progress is not None else t)
        visits = [v for v in self.travel if v[2] < t - 30 and v[2] > t - 320]
        a = sum(same_level(y, b) and abs(x - q) < 1.45 for q, b, _ in visits)
        cross = [v for v in self.crossed if t - v[2] < 330]
        cycle = any(
            same_level(xy[1], y) and abs(xy[0] - x) < 2.6 for xy, _, when in cross if t - when >= 8
        )
        return age, cycle, a

    def available(self, g, s, t, goal, n):
        x, y = s["footX"], s["footY"]
        dx = goal["x"] - x
        d = sign(dx)
        route = []
        # Include visible progress along this deck toward a new takeoff point.
        for k in (1, -1):
            remaining = (n.edge(k) - x) * k
            free = dx_limit(s, k)
            margin = free - remaining
            if margin > 0.41 and free > 1.5:
                if remaining > 0.55 or (k == d and margin > 1.65):
                    target = x + k * min(5.25, free - 0.14, max(0.82, remaining + 0.72))
                    if self.last_good and k == d and abs(target - x) > abs(dx):
                        target = goal["x"]
                    landing = Deck(target - 0.26, target + 0.26, y, 0)
                    route.append(
                        Link(
                            n,
                            landing,
                            "walk",
                            x,
                            target,
                            12 * abs(x - target),
                            g.price(target, y, t),
                            0.68,
                        )
                    )
            elif remaining > 0.62 and free > 1.3:
                tx = x + k * min(5.0, free - 0.35, remaining - 0.2)
                route.append(
                    Link(
                        n,
                        Deck(tx - 0.14, tx + 0.14, y, 0),
                        "walk",
                        x,
                        tx,
                        12 * abs(tx - x),
                        0,
                        0.45,
                    )
                )
        for e in g.traces:
            if (
                e.mode in ("drop", "bridge", "fall", "rise", "pad", "walk", "bounce")
                and g.ban.get(e.key(), 0) < t
            ):
                route.append(e)
        return route

    def evaluate(self, g, s, t, goal, e):
        x, y = s["footX"], s["footY"]
        m = e.dst
        dx = goal["x"] - x
        d = sign(dx)
        target = m.secure(goal["x"], 0.46)
        along_gain = abs(dx) - abs(target - goal["x"])
        vertical = abs(y - goal["y"]) - abs(m.y - goal["y"])
        # How much of this option offers room to continue instead of returning?
        extent = min(4.6, abs(target - e.target))
        navigable = (2.1 if m.kind == 2 else 1.0) if m.span() >= 1.2 else 0.22
        visited = sum(
            (t - when) < 330 and abs(a - e.target) < 1.35 and abs(b - m.y) < 0.48
            for a, b, when in self.travel
        )
        # Symmetric A->B->A changes have much less evidence of useful progress.
        reverse = sum(
            t - when < 310
            and same_level(p[1], m.y)
            and same_level(y, q[1])
            and abs(e.target - p[0]) < 2.2
            for p, q, when in self.crossed
        )
        exposure = max(g.price(target, m.y, t), e.risk)
        danger = 8 * float(exposure > 2.8) + 0.35 * exposure
        ahead = (target - x) * d
        change = abs(target - x) + 0.8 * abs(y - m.y)
        exploration = 1.25 * min(4, max(0, change))
        if m.kind == 0 and e.mode == "walk":
            exploration += min(3, dx_limit(s, d) - abs(e.target - x)) if ahead > 0 else 0
        efficacy = (
            1.2 * clamp(along_gain, -9, 10)
            + 0.95 * clamp(vertical, -6, 6)
            + 0.9 * extent
            + navigable
        )
        penalty = (
            4.4 * min(4, reverse)
            + min(6, 0.52 * visited)
            + 7 * g.edge_errors[e.key()]
            + 11 * self.fail[e.key()]
            + danger
            + 0.048 * e.cost
            + e.uncertainty
        )
        score = efficacy + exploration - penalty
        return dict(
            value=round(score, 3),
            gain=round(along_gain, 3),
            vertical=round(vertical, 3),
            revisits=visited,
            reversed=reverse,
            exposure=round(exposure, 3),
            motion=e.row(),
        )

    def advise(self, g, s, t, goal, proposal):
        self.assessment = None
        if not s["grounded"] or not g.current or s["blocked"] or not goal:
            return
        x, y = s["footX"], s["footY"]
        if abs(goal["x"] - x) < 2.3 and abs(goal["y"] - y) < 1.2:
            self.in_use = None
            return
        if self.in_use:
            e, when, identity = self.in_use
            if (
                t - when < 161
                and same_level(e.src.y, y)
                and goal.get("uid") == identity
                and e.src.inside(x, 0.48)
            ):
                if e.mode != "walk" or abs(x - e.target) > 0.24:
                    return (e,)
            self.in_use = None
        age, cycle, visits = self.recurrent(g, x, y, t)
        if t < self.cool or age < 176 or not (cycle or visits >= 16 or age >= 316):
            return
        choices = self.available(g, s, t, goal, g.current)
        options = [(self.evaluate(g, s, t, goal, e), e) for e in choices]
        if not options:
            return
        ranked = sorted(options, key=lambda pair: pair[0]["value"], reverse=True)
        best, chosen = ranked[0]
        baseline = proposal[0] if proposal else None
        if (
            baseline
            and chosen.mode == baseline.mode
            and abs(chosen.target - baseline.target) < 0.5
            and same_level(chosen.dst.y, baseline.dst.y)
        ):
            return
        if best["value"] < -4.5:
            return
        self.assessment = dict(
            window=age,
            cycle=cycle,
            visits=visits,
            choices=[r for r, _ in ranked[:6]],
            original=baseline.row() if baseline else None,
            prior_gain=self.novel,
        )
        self.in_use = (chosen, t, goal.get("uid"))
        self.changes += 1
        self.cool = t + 68
        return (chosen,)
