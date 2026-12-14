"""Streaming NumPy agent. The caller owns a sensor stream, not a script or a test index."""

from common55 import *
from episode55 import Run
from control55 import models, PUBLIC


class SkulAgent55:
    """One instance per sequential control stream."""

    MODES = ("near", "budget", "student", "critic", "neural_hold", "no_hold")

    def __init__(self, mode="near", rooms=1, limit=3800, surface=False):
        if mode not in self.MODES or rooms not in (1, 2) or limit < 1:
            raise ValueError("controller configuration")
        if (ROOT / "digests.json").exists():
            verify(read(ROOT / "digests.json"))
        self.surface = bool(surface)
        self.nets = models()
        self.mode = mode
        self.rooms = rooms
        self.limit = limit
        self.current = None
        self.pending = None
        self.status = None

    def reset(self, observation):
        if self.surface:
            from surface55 import SpatialRun

            engine = SpatialRun
        else:
            engine = Run
        self.current = engine(self.mode, observation, self.rooms, self.limit, self.nets)
        self.pending = None
        self.status = None

    def act(self):
        if self.current is None or self.status or self.pending is not None:
            raise RuntimeError("start a new run or acknowledge the previous command")
        decision, self.pending = self.current.select()
        return dict(key=self.pending, mask=wire54(self.pending), decision=decision)

    def observe(self, new):
        if self.pending is None:
            raise RuntimeError("unsolicited frame")
        event, self.status = self.current.tick(self.pending, new)
        self.pending = None
        return event, self.status

    def summary(self):
        return self.current.summary()


def sample(s):
    names = set(PUBLIC) | set(
        "room map chapter skull nextSkull difficulty rookie traits unityFrame held outcome damage".split()
    )
    if "localSurface" in s:
        names.add("localSurface")
    return {k: s[k] for k in sorted(names)}


def validate(t, reader):
    instance = SkulAgent55(t["arm"], t["need"], t["limit"], t.get("surface", False))
    nxt = None
    pending = None
    ticks = decisions = 0
    for q in reader:
        k = q["kind"]
        if k == "spawn":
            instance.reset(sample(q["state"]))
        elif k == "decision":
            pending = q
        elif k == "frame":
            act = instance.act()
            assert act["key"] == q["key"]
            d = act["decision"]
            if d:
                assert (
                    pending
                    and d.get("slot") == pending.get("slot")
                    and d["task"] == pending["task"]
                    and d["code"] == pending["code"]
                )
                decisions += 1
            else:
                assert pending is None
            pending = None
            event, nxt = instance.observe(sample(q["state"]))
            for f in ("loss", "heal", "arrived", "level", "deaths", "responsive"):
                assert event.get(f) == q.get(f), (ticks, f)
            ticks += 1
    assert nxt == t["status"] or t["status"] == "excerpt" and not nxt
    return ticks, decisions


if __name__ == "__main__":
    assert __debug__
    for q in stream(ROOT / "examples.jsonl.gz"):
        print(q["case"]["arm"], validate(q["case"], iter(q["data"])))
