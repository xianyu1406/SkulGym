"""CPU inference for the standalone policy bundle. Run python portable.py to check one real example."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if (HERE / "actor.npz").is_file():
    MODEL = HERE
else:
    MODEL = HERE.parents[1] / "reports-v4/model"
    sys.path.insert(0, str(HERE.parents[1] / "src/skulgym/duel"))
from signals import CODES, WIDTH, expand, inference, visible  # noqa: E402


class Agent:
    def __init__(self):
        model = MODEL / "actor.npz"
        actual = hashlib.sha256(model.read_bytes()).hexdigest()
        if actual != "f146578d4a6690379bd8fbb15012a3b9cba5798f09e0787ee23b66155c9af60e":
            raise ValueError("Actor digest mismatch")
        with np.load(model, allow_pickle=False) as data:
            self.weights = dict(data)
        self.reset()

    def reset(self):
        self.key = -1
        self.previous = np.zeros(WIDTH, dtype=np.float32)

    def decide(self, raw, vx):
        now = visible(raw, self.key, vx)
        x = np.concatenate((now, self.previous))
        self.key = CODES[int(inference(self.weights, x).argmax())]
        self.previous = now
        return expand(self.key, 4)


if __name__ == "__main__":
    agent = Agent()
    if (HERE / "example.json").is_file():
        sample = json.loads((HERE / "example.json").read_text(encoding="utf8"))
        for step in sample:
            assert agent.decide(step["raw"], step["vx"]) == step["expected"]
        print("Verified", len(sample), "decisions on live trial #027")
    else:
        print("SkulAgent 2 actor loaded successfully")
