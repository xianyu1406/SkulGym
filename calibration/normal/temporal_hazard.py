"""A causal memory of persistent floor markings. Can be ablated separately.

No projectile source, identity, room or time enters the MLP except to link
a cast to the correct observed actor and measure the age of that cast.
"""

from ground_chant import Chant

SIZE = 12


class Traces:
    def __init__(self):
        self.chant = Chant()
        self.at = -1

    def push(self, b, s, t):
        if t <= self.at:
            return
        self.at = t
        self.chant.observe(b, s, t)

    def features(self, s, t, uid, face):
        available = [p for p in self.chant.fields.values() if p["uid"] == uid and p["off"] >= t]
        if not available:
            return [0.0] * SIZE
        y = s["footY"]
        x = s["footX"]
        p = min(available, key=lambda v: abs(v["x"] - x))
        rx = (p["x"] - x) * face
        margin = 2.34 - abs(rx)
        begin = p["on"] - t
        end = p["off"] - t
        return [
            1.0,
            rx / 4,
            margin,
            margin >= 0,
            (p["y"] - y) / 2,
            begin / 32,
            end / 80,
            begin <= 6,
            begin <= 13,
            begin <= 24,
            margin >= 0 and begin <= 6,
            margin >= 0 and begin <= 13,
        ]
