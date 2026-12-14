"""Single-episode live adapter. A fixed V5 actor consumes the newly ordered state."""

from pathlib import Path
import hashlib
import json
from policy51 import policies, decision, alternate, expand
from online41 import History


class Pilot:
    def __init__(self, mode="active"):
        if mode not in ("opening", "active"):
            raise ValueError(mode)
        self.mode = mode
        self.models = policies()
        self.remaining = 0

    def reset(self, ids, near, window=0, uses=0):
        if len(set(ids)) != 2 or len(ids) != 2 or near not in (0, 1):
            raise ValueError("need two unique, stable IDs and a near slot")
        self.ids = tuple(ids)
        self.current = near
        self.h = History()
        self.h.window = window
        self.h.uses = uses
        self.opening = True
        self.age = 0
        self.dead = set()
        self.remaining = 0

    def act(self, visible, vx, cd):
        if self.remaining or len(self.dead) == 2:
            raise RuntimeError("not a decision boundary")
        raw = visible | dict(
            objects=[
                visible["objects"][i] if self.ids[i] not in self.dead else None
                for i in (self.current, 1 - self.current)
            ]
        )
        x = self.h.observe(raw, vx, cd)
        vote = decision(x, self.mode, self.models, self.opening, self.age)
        if vote["swap"]:
            self.current = 1 - self.current
        self.h.commit(alternate(x) if vote["swap"] else x, vote["code"])
        self.age = 1 if (not self.opening and vote["swap"]) else min(4, self.age + 1)
        self.opening = False
        self.remaining = 4
        return self.ids[self.current], expand(vote["code"], 4)

    def tick(self, dash, ready, deaths):
        if self.remaining <= 0:
            raise RuntimeError("a decision is required")
        self.remaining -= 1
        self.h.tick(dash, ready)
        self.dead.update(set(deaths) & set(self.ids))
        if self.ids[self.current] in self.dead and len(self.dead) == 1:
            self.current = 1 - self.current
            x = self.h.previous
            self.h.previous = x.copy()
            self.h.previous[12:24] = x[24:36]
            self.h.previous[24:36] = x[12:24]


def replay():
    base = Path(__file__).resolve().parent
    for mode in ("opening", "active"):
        s = json.loads((base / (mode + "-sample.json")).read_text(encoding="utf8"))
        pilot = Pilot(mode)
        pilot.reset(**s["init"])
        for d in s["calls"]:
            ident, code = pilot.act(d["visible"], d["vx"], d["cd"])
            assert ident == d["target"] and code[: len(d["keys"])] == d["keys"]
            for flags in d["events"]:
                pilot.tick(*flags)
        assert len(pilot.dead) == 2
        print(mode, s["trial"], "verified", len(s["calls"]), "online decisions")


if __name__ == "__main__":
    replay()
