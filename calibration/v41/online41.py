"""NumPy-only live observation adapter. No torch, simulation state or case identifiers."""

import sys
from pathlib import Path
import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2] / "src/skulgym/duel"))
from signals import CODES, WIDTH, visible, inference, rule


class History:
    """dashCd is the observed remainPercent. A chain timer is reconstructed from starts."""

    def __init__(self):
        self.last = -1
        self.previous = np.zeros(WIDTH, np.float32)
        self.window = 0
        self.uses = 0

    def tick(self, dash, ready):
        if dash:
            self.uses = 2 if self.window > 0 else 1
            self.window = 0 if self.uses == 2 else 24
        else:
            self.window = max(self.window - 1, 0)
        if not self.window and ready:
            self.uses = 0

    def observe(self, raw, vx, cd):
        x = visible(raw, self.last, vx)
        rem = round(cd * 42)
        z = np.array(
            [
                rem / 42,
                self.window / 24,
                self.uses / 2,
                0 < rem <= 4,
                x[14] * x[1] < 0,
                x[15] < 0.4,
                x[18] > 0 and x[22] > 0,
                x[30] > 0 and x[34] > 0,
            ],
            np.float32,
        )
        return np.concatenate((x, self.previous, z))

    def commit(self, x, code):
        self.previous = x[:WIDTH].copy()
        self.last = code


def decide(name, x, models, extra):
    if name == "guard":
        return rule(x), []
    if name != "agent":
        x = x[:72]
    elif not extra:
        x = x.copy()
        x[72:] = 0
    logits = inference(models[name], x)
    return CODES[int(logits.argmax())], logits.tolist()
