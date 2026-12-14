"""Causal prediction along the observed velocity vector. No shot age required."""

from math import hypot
from functools import lru_cache
from pathlib import Path
import json


@lru_cache(maxsize=1)
def acceleration():
    file = Path(__file__).resolve().parents[2] / "configs/normal/accel01.json"
    return json.loads(file.read_text(encoding="utf8"))


def trajectory(u, v, params, until):
    start = hypot(u, v)
    current = start
    dist = 0.0
    for _ in range(until):
        travel, difference = params[min(len(params) - 1, round(current * 500))]
        current = max(0.0, current + difference)
        dist += travel
        yield dist / max(0.0001, start)
