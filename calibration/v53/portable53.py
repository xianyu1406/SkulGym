"""NumPy-only public streaming controller. The caller supplies public observations and death receipts."""

from common53 import *
from threat53 import actors, Driver
from pilot52 import expand


class Controller:
    MODES = [
        "near",
        "urgent",
        "all",
        "rule",
        "all_rule",
        "neural",
        "masked",
        "rule_hold",
        "neural_hold",
    ]

    def __init__(self, mode="neural"):
        if mode not in self.MODES:
            raise ValueError(mode)
        if (ROOT / "digests.json").exists():
            verify(read(ROOT / "digests.json"))
        self.mode = mode
        self.nets = actors(True)

    def reset(self, ids, sensor, visible, window=0, uses=0):
        from coast53 import Coast

        policy = Coast if self.mode.endswith("_hold") else Driver
        self.p = policy(self.nets, self.mode, ids)
        self.p.core.h.window = window
        self.p.core.h.uses = uses
        self.p.tracker.observe(sensor)
        self.visible = visible
        self.sensor = sensor
        self.remaining = 0

    def act(self, vx):
        if self.remaining or len(self.visible["objects"]) != len(self.p.core.ids):
            raise RuntimeError("command cadence or binding")
        self.p.core.vx = vx
        d = self.p.act(self.sensor, self.visible)
        self.remaining = 4
        self.last = d
        return self.p.core.ids[d["slot"]], expand(d["code"], 4)

    def tick(self, sensor, visible, dash, death_ids):
        if self.remaining <= 0 or sensor["frame"] != self.sensor["frame"] + 1:
            raise RuntimeError("missing input or skipped frame")
        self.remaining -= 1
        self.p.tracker.observe(sensor)
        self.p.core.tick(
            visible, dash, [self.p.core.ids.index(u) for u in death_ids if u in self.p.core.ids]
        )
        self.visible = visible
        self.sensor = sensor


def sensor(s):
    v = {
        k: s[k]
        for k in (
            "enemyIds",
            "enemyNames",
            "frame",
            "orbs",
            "halfWidth",
            "bodyHeight",
            "footX",
            "footY",
            "dashCd",
        )
    }
    v["events"] = [
        {k: e[k] for k in ("kind", "src", "shot")} for e in s["events"] if e["kind"] == "fire"
    ]
    return v


def check_example(ex):
    p = Controller(ex["mode"])
    p.reset(**ex["initial"])
    for q in ex["steps"]:
        who, keys = p.act(q["vx"])
        assert who == q["target"] and keys[: len(q["keys"])] == q["keys"]
        for frame in q["receipts"]:
            p.tick(*frame)
    assert p.p.core.slot == -1
    return len(ex["steps"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    for x in read(ROOT / "examples.json"):
        print(x["mode"], x["trial"], check_example(x), "decisions verified")
