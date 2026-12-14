"""Pure NumPy online controller, navigation included. Does not start a game."""

from common54 import *
from evidence54 import receipt
from controls54 import expand54, frozen_expand
from pilot54 import Board, weights, manual
from adjust54 import Alternate
from pilot52 import sense_real
from threat53 import actors
from cap54 import Bounded


class Controller:
    MODES = (
        "near",
        "nearest_live",
        "ranged",
        "manual",
        "tuned",
        "budget",
        "route",
        "linear",
        "eta",
        "utility",
        "urgent",
        "rule",
        "rule_hold",
        "neural",
        "neural_hold",
    )

    def __init__(self, mode="rule_hold", recorded=False):
        self.expand = frozen_expand if recorded else expand54
        if mode not in self.MODES:
            raise ValueError(mode)
        if (ROOT / "digests.json").exists():
            verify(read(ROOT / "digests.json"))
        self.mode = mode
        self.ground = mode in ("urgent", "rule", "rule_hold", "neural", "neural_hold")
        self.nets = actors(True) if self.ground else weights()
        self.theta = (
            np.array(read(CFG / "selected.json")["selected"]["parameters"], np.float32)
            if mode in ("tuned", "budget")
            else manual()
        )

    def reset(self, s, ids, task="mixed", scope="B", window=0, uses=0, spawn=None):
        self.ids = list(ids)
        if not self.ids or len(set(ids)) != len(ids):
            raise ValueError("assignment")
        if self.ground:
            self.driver = Bounded(self.nets, self.mode, self.ids)
            self.driver.tracker.observe(s)
            core = self.driver.core
        else:
            core = self.driver = Alternate(ids, self.mode, self.nets, self.theta, task, scope)
            if spawn is not None:
                core.register(spawn)
            core.register(s)
        (core.h if self.ground else core.history).window = window
        (core.h if self.ground else core.history).uses = uses
        self.tick_count = self.pending = 0
        self.s = s

    def act(self):
        if self.pending:
            raise RuntimeError("not a decision boundary")
        self.foot = self.s["footX"]
        self.dt = 0.0
        if self.ground:
            visible = sense_real(self.s, self.ids)
            for k in self.driver.core.dead:
                visible["objects"][k] = None
            vote = self.driver.act(self.s, visible)
            chosen = self.ids[vote["slot"]]
        else:
            vote = self.driver.act(self.s, self.tick_count)
            chosen = vote["slot"]
        self.pending = 4
        self.last = vote
        return chosen, self.expand(vote["code"])

    def tick(self, s):
        if not self.pending or s["frame"] != self.s["frame"] + 1:
            raise RuntimeError("unacknowledged frame")
        self.pending -= 1
        self.tick_count += 1
        self.dt += s["dt"]
        if not self.ground:
            self.driver.register(s)
        d = receipt(self.s, s, {} if self.ground else self.driver.seen)
        if self.ground:
            self.driver.tracker.observe(s)
            view = sense_real(s, self.ids)
            self.driver.core.tick(
                view, d["dash"], [self.ids.index(u) for u in d["deaths"] if u in self.ids]
            )
            if not self.pending:
                self.driver.core.vx = (s["footX"] - self.foot) / self.dt
        else:
            self.driver.tick(s, d, self.tick_count)
            if set(self.ids) <= self.driver.dead:
                self.driver.after = True
            if not self.pending:
                self.driver.speed = (s["footX"] - self.foot) / self.dt
        self.s = s
        return d


def test_sample(data):
    c = Controller(data["mode"], recorded=data.get("recorded", True))
    c.reset(**data["setup"])
    for d in data["calls"]:
        target, keys = c.act()
        assert d["target"] == target and d["keys"] == keys[: len(d["keys"])]
        for s in d["states"]:
            c.tick(s)
    return len(data["calls"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    for q in read(ROOT / "examples.json"):
        print(q["mode"], q["trial"], test_sample(q), "decisions matched")
