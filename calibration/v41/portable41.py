"""Standalone CPU policy with no dependency on the simulator or game."""

from pathlib import Path
import hashlib
import json
import numpy as np
from online41 import History, decide
from signals import expand

HERE = Path(__file__).resolve().parent
MODEL = HERE if (HERE / "actor.npz").exists() else HERE.parents[1] / "reports-v4.1/model"


class Agent:
    def __init__(self):
        p = MODEL / "actor.npz"
        if (
            hashlib.sha256(p.read_bytes()).hexdigest()
            != "6042246602a5f0975e6ca14d7bdbfe838adf9a567eb1a7fc94d0621a915cc92c"
        ):
            raise ValueError("Unexpected V4.1 model")
        with np.load(p, allow_pickle=False) as z:
            self.models = {"agent": dict(z)}
        self.reset()

    def reset(self):
        self.history = History()

    def act(self, visible, vx):
        # The selected noextra branch masks all eight additional public features.
        x = self.history.observe(visible, vx, 0)
        key, _ = decide("agent", x, self.models, False)
        self.history.commit(x, key)
        return expand(key, 4)


if __name__ == "__main__":
    agent = Agent()
    if (HERE / "example.json").exists():
        data = json.loads((HERE / "example.json").read_text(encoding="utf8"))
        for i,row in enumerate(data):
            n=len(row["expected"])
            assert n==4 or (i==len(data)-1 and 1<=n<4)
            # The callback stops the final decision at the target's death.
            assert agent.act(row["visible"], row["vx"])[:n] == row["expected"]
        print("Verified", len(data), "decisions from trial 008")
    else:
        print("SkulAgent V4.1 loaded")
