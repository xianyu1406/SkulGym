"""Public NumPy inference entry. Inputs use the order of the spawn IDs."""

from common52 import *
from pilot52 import Pilot, networks, expand, sense_real
from score52 import bind


class Controller:
    def __init__(self, arm="near", capacity=8):
        digests = ROOT / "digests.json"
        if digests.exists():
            verify(read(digests))
        self.nets = networks(OUT / "model/selected.npz")
        if arm not in ("near", "nearest_live", "urgent", "active", "defence", "all", "masked"):
            raise KeyError(arm)
        self.arm = arm
        self.capacity = capacity

    def reset(self, ids, targets=3, window=0, uses=0):
        if len(ids) > self.capacity:
            raise OverflowError("capacity exceeded")
        self.pilot = Pilot(self.nets, self.arm, ids, targets)
        self.pilot.h.window = window
        self.pilot.h.uses = uses
        self.remaining = 0

    def act(self, visible, cd, vx):
        if self.remaining:
            raise ValueError("one decision per window")
        if len(visible["objects"]) != len(self.pilot.ids):
            raise ValueError("observation cardinality")
        self.pilot.vx = vx
        d = self.pilot.act(visible, cd)
        self.remaining = 4
        return self.pilot.ids[d["slot"]], expand(d["code"], 4)

    def tick(self, visible, dash, death_ids):
        if self.remaining <= 0:
            raise RuntimeError("missing decision")
        self.remaining -= 1
        self.pilot.tick(
            visible, dash, [self.pilot.ids.index(x) for x in death_ids if x in self.pilot.ids]
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    for trial in read(ROOT / "examples.json"):
        p = Controller(trial["arm"])
        p.reset(**trial["setup"])
        for call in trial["calls"]:
            id, keys = p.act(*call["input"])
            assert id == call["target"] and keys[: len(call["keys"])] == call["keys"]
            for receipt in call["receipts"]:
                p.tick(*receipt)
        assert p.pilot.slot == -1
        print(trial["arm"], trial["id"], len(trial["calls"]), "decisions verified")
