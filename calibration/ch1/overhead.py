"""Observe interrupted ascents and deep landings using measured local rays.
No hazard layer, stage identity, absolute cell or label is used by the predictor.
"""

import math


def projected(v, dt):
    return (v * dt - 0.33333333333 * dt * (dt + 1)) / 60


def surface(s):
    h = s["bodyHeight"] * 0.5
    return s["rays"][4] + h, s["rays"][12] - h


def features(s, d):
    up, down = surface(s)
    v = s["vy"]
    path = d.get("path") or {}
    aim = path.get("air_target") or path.get("aim")
    if aim is None and isinstance(d.get("flight"), dict):
        f = d["flight"]
        aim = [f["aim"], f["y"]]
    delta = (aim[0] - s["footX"], aim[1] - s["footY"]) if aim else None
    q = projected(v, min(8, max(0, int(v * 1.5))))
    next_dy = projected(v, 7)
    ceiling = v > 0.8 and up < q + 1.77
    floor = v < -9 and 0 < down < -next_dy + 0.84
    near = bool(delta and -3.1 < delta[1] < 0.29 and abs(delta[0]) < 1.72)
    return dict(
        up=round(up, 3),
        down=round(down, 3),
        v=round(v, 3),
        h=round(q, 3),
        dy7=round(next_dy, 3),
        ceiling=ceiling,
        floor=floor,
        near=near,
        dx=round(delta[0], 2) if delta else None,
        dy=round(delta[1], 2) if delta else None,
    )
