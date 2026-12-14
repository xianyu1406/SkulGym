"""Pre-training acquisition and split design. No scored action is used to choose a test case."""

import random
import numpy as np
from common52 import *
from score52 import bind
from pilot52 import sense_real


def spec(seed, keys, group, name, arm="screen"):
    return dict(
        name=name,
        arm=arm,
        seed=seed,
        room="06(Clone)" if seed == 17 else "24(Clone)",
        count=4 if seed == 17 else 8,
        keys=keys,
        group=group,
        limit=720,
        lead=0,
        rep=1,
    )


def candidates():
    cases = []

    def add(z, g, keys):
        cases.append(spec(z, keys, g, f"P{len(cases):02}"))

    for z in (17, 694):
        for k in (
            ([1] * 4, [2] * 9, [0] * 22 + [1] * 9)
            if z == 17
            else ([2] * 14, [2] * 37 + [0] * 7, [2] * 59)
        ):
            add(z, "continuous", k)
    for d, r, y in ((1, 6, 77), (2, 12, 74), (1, 13, 80), (2, 4, 96), (1, 2, 105), (2, 8, 88)):
        add(17, "flank" if y < 85 else "cross", [d] * r + [0] * (y - r))
    for k in (
        [2] * 98,
        [2] * 110,
        [2] * 114 + [0] * 14,
        [2] * 103 + [0] * 25,
        [2] * 115 + [1] * 11,
    ):
        add(694, "same", k)
    for z, n, d, e, a in (
        (17, 30, 8, 7, 30),
        (17, 32, 7, 8, 35),
        (17, 23, 7, 8, 38),
        (17, 49, 8, 7, 27),
        (694, 67, 8, 7, 32),
        (694, 66, 8, 8, 25),
        (694, 78, 8, 7, 24),
    ):
        add(z, "cooldown", [2 if z == 694 else 0] * n + [d] + [0] * 15 + [e] + [0] * a)
    for z, n, h in (
        (694, 111, 99),
        (694, 107, 105),
        (694, 94, 109),
        (694, 115, 96),
        (17, 61, 136),
        (17, 60, 132),
        (17, 65, 117),
        (17, 63, 102),
    ):
        add(z, "handover", [2 if z == 694 else 0] * n + (([9] + [0] * 7) * 19)[:h])
    return cases


def inspect(t, phase="screen"):
    q = lines(OUT / phase / t["file"])
    spawn = q[0]["state"]
    s = next(v["state"] for v in reversed(q) if "state" in v and v["kind"] != "frame")
    objs = sense_real(s, t["ids"])["objects"]

    def attr(o):
        if not o:
            return [0, 0, 0, 0]
        return [
            round(o["dx"], 3),
            int(o["hp"]),
            o["face"],
            round(o["progress"] * 105) if o["action"] == "Attack" else 0,
        ]

    actors = list(map(attr, objs))
    return dict(
        name=t["name"],
        seed=t["seed"],
        group=t["group"],
        status=t["status"],
        prefix_loss=s["taken"],
        x=round(s["x"] - spawn["x"], 3),
        face=s["facing"],
        cd=round(s["dashCd"] * 42),
        mode=s["motionClip"],
        actors=actors,
        wind=sum(0 < a[3] <= 45 for a in actors[:3]),
        both=min(a[0] for a in actors[:3]) < 0 < max(a[0] for a in actors[:3]),
        low=min(a[1] for a in actors[:3]),
    )


if __name__ == "__main__":
    write(OUT / "screen-order.json", candidates())
