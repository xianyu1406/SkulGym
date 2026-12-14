"""Standalone CPU inference from canonical visible readings. Run this module for a tape check."""

import json
import hashlib
from pathlib import Path
import numpy as np
from signals import expand, inference, CODES
from online41 import History

HERE = Path(__file__).resolve().parent


class Pilot:
    def __init__(self, folder):
        folder = Path(folder)
        path = folder / "actor.npz"
        config = json.loads((folder / "settings.json").read_text(encoding="utf8"))
        self.extra = bool(config["extra"])
        with np.load(path, allow_pickle=False) as z:
            self.actor = dict(z)

    def reset(self, ids, slot=0, window=0, uses=0):
        if len(ids) != 2 or len(set(ids)) != 2 or slot not in (0, 1):
            raise ValueError("two distinct bound IDs required")
        self.ids = tuple(ids)
        self.slot = slot
        self.dead = set()
        self.history = History()
        self.history.window = window
        self.history.uses = uses

    def decision(self, visible, vx, cd):
        if len(self.dead) == 2:
            raise RuntimeError("episode complete")
        raw = visible if not self.slot else visible | dict(objects=visible["objects"][::-1])
        x = self.history.observe(raw, vx, cd)
        if not self.extra:
            x[72:] = 0
        code = CODES[int(inference(self.actor, x).argmax())]
        self.history.commit(x, code)
        return expand(code, 4)

    def tick(self, dash, ready, confirmed_kill_ids):
        self.history.tick(dash, ready)
        self.dead.update(set(confirmed_kill_ids) & set(self.ids))
        if len(self.dead) == 1 and self.ids[self.slot] in self.dead:
            self.slot = 1 - self.slot
            prev = self.history.previous
            self.history.previous = np.concatenate([prev[:12], prev[24:36], prev[12:24]])


def check():
    for name in ("frozen", "candidate"):
        folder = HERE / name
        model = Pilot(folder)
        sample = json.loads((folder / "example.json").read_text(encoding="utf8"))
        assert hashlib.sha256((folder / "actor.npz").read_bytes()).hexdigest() == sample["actor"]
        model.reset(**sample["init"])
        for q in sample["calls"]:
            assert model.slot == q["slot"]
            cmd = model.decision(q["visible"], q["vx"], q["cd"])
            assert cmd[: len(q["keys"])] == q["keys"]
            for events in q["events"]:
                model.tick(*events)
        assert len(model.dead) == 2
        print(name, sample["id"], len(sample["calls"]), "decisions verified")


if __name__ == "__main__":
    check()
