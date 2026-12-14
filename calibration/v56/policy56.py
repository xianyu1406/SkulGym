"""Factorial room policy. All groups share one active roster, low-level model and observation budget."""

from common56 import *
from surface55 import SpatialController
from episode55 import Run
from ledger56 import account
from risk56 import Memory
from route56 import Connections
from control55 import CODES


def correvent(event, a, seen):
    event.update(
        ledger=a,
        loss=a["damage"],
        heal=a["heal"],
        incoming=[
            [
                v["uid"],
                v["damage"],
                v["move"],
                v["shot"],
                seen.get(v["uid"], "unknown"),
                v["evaded"],
                v["immune"],
            ]
            for v in a["contacts"]
        ],
    )
    return event


class Agent(SpatialController):
    def __init__(self, arm, nets=None):
        if arm not in ("A", "B", "C", "D"):
            raise ValueError(arm)
        self.variant = arm
        self.multi = arm in ("B", "D")
        self.protect = arm in ("C", "D")
        super().__init__("near", nets)

    def reset_area(self):
        super().reset_area()
        self.memory = Memory()
        if self.multi:
            self.route = Connections(self.memory.price if self.protect else None)

    def tick(self, b, s, t):
        sites = self.danger_sites[:]
        out = super().tick(b, s, t)
        book = account(b, s)
        if not any(e["damage"] and e["uid"] not in self.seen for e in book["contacts"]):
            self.danger_sites = sites
            self.route.exposure = sites
        self.memory.update(b, s, t, book, self.seen)
        return correvent(out, book, self.seen)

    def act(self, s, t):
        d = super().act(s, t)
        key, reason, warnings = self.memory.choose(s, t, d, self.route, self.protect)
        old = d["code"]
        if key != old:
            self.f.history.last = key if key in CODES else 0
            if key // 3 != old // 3:
                self.route.cancel(t)
            self.interrupted = d["task"]
        d.update(
            code=int(key),
            risk=warnings,
            pre_risk_key=old,
            risk_vote=reason,
            history_size=len(self.memory.points),
        )
        if self.multi:
            self.route.record_command(s, t, d)
            d.update(
                routes=self.route.candidates,
                edge_result=self.route.last_transition,
                known_cells=len(self.route.visits),
                graph_edges=sum(map(len, self.route.links.values())),
            )
            self.route.last_transition = None
            self.route.candidates = []
        return d


class Runner(Run):
    def __init__(self, arm, s, need=1, limit=3800, nets=None):
        super().__init__("near", s, need, limit, nets)
        self.c = Agent(arm, self.c.nets)
        self.c.observe(s, 0)
        self.totals = Counter()

    def tick(self, key, s):
        old = self.prev
        before_loss, before_gain = self.loss, self.heal
        known = self.c.seen
        ev, stop = super().tick(key, s)
        if "ledger" not in ev:
            correvent(ev, account(old, s), known)
        a = ev["ledger"]
        ev.update(loss=a["damage"], heal=a["heal"])
        self.loss = before_loss + a["damage"]
        self.heal = before_gain + a["heal"]
        for k in ("taken", "shield", "overflow", "residual", "untied", "unmatched", "identity"):
            self.totals[k] += a[k]
        self.totals["residual_abs"] += abs(a["residual"])
        return ev, stop

    def summary(self):
        return super().summary() | dict(health=dict(self.totals))
