"""Independent deployment. Only NumPy and the three observation adapters are needed."""

from pathlib import Path
import hashlib, json
from online41 import History
from control511 import models, selection, alternate, expand
from defence511 import adapt, add_models
from common511 import OUT

MODES = (
    "active",
    "hold_active",
    "key_gate",
    "near",
    "nearest_live",
    "opening",
    "target_ft",
    "defence",
)


class Controller:
    def __init__(self, mode="near"):
        if mode not in MODES:
            raise ValueError(mode)
        self.arm = mode
        self.policy = "active" if mode == "target_ft" else mode
        self.nets = adapt(dict(arm=mode), add_models(models("exam"), OUT / "model"))

    def reset(self, ids, near, window=0, uses=0):
        if len(ids) != 2 or len(set(ids)) != 2 or near not in (0, 1):
            raise ValueError("need two fixed spawn IDs and a nearest slot")
        self.ids = tuple(ids)
        self.slot = near
        self.h = History()
        self.h.window = window
        self.h.uses = uses
        self.open = True
        self.age = 0
        self.dead = set()
        self.remaining = 0

    def act(self, visible, vx, cd):
        if self.remaining or len(self.dead) == 2:
            raise RuntimeError("outside a decision boundary")
        raw = visible | dict(
            objects=[
                None if self.ids[i] in self.dead else visible["objects"][i]
                for i in (self.slot, 1 - self.slot)
            ]
        )
        x = self.h.observe(raw, vx, cd)
        vote = selection(x, self.policy, self.nets, self.open, self.age)
        if vote["swap"]:
            self.slot = 1 - self.slot
        self.h.commit(alternate(x) if vote["swap"] else x, vote["code"])
        self.age = 1 if (not self.open and vote["swap"]) else min(4, self.age + 1)
        self.open = False
        self.remaining = 4
        return self.ids[self.slot], expand(vote["code"], 4)

    def tick(self, dash, ready, deaths):
        if self.remaining <= 0:
            raise RuntimeError("missing decision")
        self.remaining -= 1
        self.h.tick(dash, ready)
        self.dead.update(set(deaths) & set(self.ids))
        if len(self.dead) == 1 and self.ids[self.slot] in self.dead:
            self.slot = 1 - self.slot
            f = self.h.previous.copy()
            self.h.previous[12:24] = f[24:36]
            self.h.previous[24:36] = f[12:24]


def check():
    for mode in MODES:
        path = Path(__file__).with_name(mode + "-sample.json")
        data = json.loads(path.read_text(encoding="utf8"))
        p = Controller(mode)
        p.reset(**data["init"])
        for d in data["calls"]:
            target, keys = p.act(d["visible"], d["vx"], d["cd"])
            assert target == d["target"] and keys[: len(d["keys"])] == d["keys"]
            for t in d["events"]:
                p.tick(*t)
        assert len(p.dead) == 2
        print(mode, data["trial"], "verified", len(data["calls"]))


if __name__ == "__main__":
    check()
