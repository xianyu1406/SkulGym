"""Plain data contracts; no training imports in the live interpreter."""

from pathlib import Path
import sys, hashlib, json, csv, gzip, math, datetime, random
from collections import Counter, defaultdict
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "calibration/v53"))
from common53 import (
    OUT as V53,
    V52,
    stream,
    group,
    verify,
    check,
    csvout,
    csvread,
    sha,
    read,
    write,
    now,
    digest,
)

OUT = ROOT / "reports-v5.4"
CFG = ROOT / "configs/v5.4"


def wire54(code):
    if 0 <= code <= 11:
        return (code % 3) | ((0, 16, 32, 64)[code // 3])
    if code == 96:
        return 24
    if code == 97:
        return 8
    if code == 98:
        return 2048
    raise ValueError(code)


def expand54(code, n=4):
    if not 1 <= n <= 4:
        raise ValueError(n)
    return [code] + [(code % 3 if code < 6 or 9 <= code < 12 else 8 if code == 96 else 0)] * (n - 1)


def entities(s):
    return [
        dict(
            uid=u,
            kind=z,
            dx=v[0],
            dy=v[1],
            x=s["x"] + v[0],
            y=s["y"] + v[1],
            vx=v[2],
            vy=v[3],
            hp=v[4],
            maxhp=v[5],
            face=v[6],
            width=v[8],
            height=v[9],
            age=v[10],
            clip=s["enemyMotionClips"][j] or "",
            stun=bool(v[11]),
            immune=bool(v[12]),
        )
        for j, (u, z) in enumerate(zip(s["enemyIds"], s["enemyNames"], strict=True))
        for v in [s["enemies"][13 * j : 13 * j + 13]]
    ]


def say(r):
    return json.dumps(
        r, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=lambda x: x.item()
    )


def refphase(name):
    m = read(OUT / name / "session.json")
    check(m)
    return m["trials"]


def manifest(paths):
    return {q.relative_to(ROOT).as_posix(): sha(q) for q in paths}
