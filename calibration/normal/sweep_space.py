"""Observation encoder shared by the offline geometry model and CPU adapter.
All distances are player-relative. Prediction directions are enemy-relative.
Only logged past observations and the current public input view are used.
"""

import math
import numpy as np
from forecast import Context

ACTIONS = (
    "stand",
    "walk_back",
    "walk_front",
    "jump",
    "jump_back",
    "jump_front",
    "burst_back",
    "burst_front",
)
ENDS = (6, 13, 24)


class History:
    def __init__(self):
        self.base = Context()
        self.track = {}
        self.at = -1
        self.cache = []

    def encode(self, s, t, foes):
        if self.at == t:
            return self.cache
        self.at = t
        actors = {a["uid"]: a for a in foes}
        result = []
        for uid, v, tags in self.base.encode(s, t, foes):
            q = actors[uid]
            prev = self.track.get(uid)
            step = q["age"]
            if (
                not prev
                or t - prev["t"] > 12
                or prev["clip"] != q["clip"]
                or step is None
                or prev["phase"] is None
                or step < prev["phase"] - 0.01
            ):
                prev = dict(
                    t=t,
                    clip=q["clip"],
                    phase=step,
                    start=t,
                    x=q["dx"] + s["footX"],
                    y=q["dy"] + s["footY"],
                    face=q["face"],
                    begin=step,
                )
            elapsed = t - prev["start"]
            rate = max(0.0, min(0.12, ((step or 0.0) - (prev["begin"] or 0.0)) / max(elapsed, 1)))
            extra = [
                (q["dx"] + s["footX"] - prev["x"]) * q["face"] / 6.0,
                (q["dy"] + s["footY"] - prev["y"]) / 5.0,
                prev["face"] == q["face"],
                min(elapsed / 60.0, 3.0),
                step is None,
                rate * 60.0,
            ]
            if step is not None:
                extra += [math.sin(2 * math.pi * step), math.cos(2 * math.pi * step)]
            else:
                extra += [0.0, 0.0]
            extra += [
                q["dx"] * q["face"] / 2.0,
                -q["dy"] / 2.0,
                s["rays"][0 if q["face"] > 0 else 8] / 8,
                s["rays"][8 if q["face"] > 0 else 0] / 8,
            ]
            prev.update(t=t, phase=step)
            self.track[uid] = prev
            result.append((uid, v + extra, tags))
        self.cache = result
        return result
