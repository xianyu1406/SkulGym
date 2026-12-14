"""Geometry fitting uses only walk probes. Speeds are millimetres per 60 Hz tick."""

from common52 import *
from score52 import bind
import numpy as np, random


def calibrate(dest):
    stats = []
    for t in read(OUT / "probe/session.json")["trials"]:
        path = OUT / "probe" / t["file"]
        assert sha(path) == t["sha256"]
        frames = [r["state"] for r in lines(path)]
        start = frames[0]
        ids = bind(start)
        for j, id in enumerate(ids):
            f = []
            cast = 0
            for k, s in enumerate(frames):
                if id not in s["enemyIds"]:
                    break
                u = s["enemyIds"].index(id)
                x = s["enemies"][13 * u]
                age = (
                    round(s["enemies"][13 * u + 10] * 105)
                    if s["enemyMotionClips"][u] == "Attack"
                    else 0
                )
                f.append((k, round(1000 * (s["x"] + x - start["x"])), round(1000 * x), age))
                if any(e["kind"] == "cast" and e["src"] == id for e in s["events"]):
                    cast = k
                    break
            warn = next((k for k, v, x, h in f if h > 0), None)
            delta = np.diff([v for k, v, x, h in f if not h and (not warn or k < warn)])
            run = np.nonzero((abs(delta) >= 46) & (abs(delta) <= 62))[0]
            stats.append(
                dict(
                    seed=t["seed"],
                    probe=t["id"],
                    slot=j,
                    spawn=f[0][1],
                    pmin=round(min(a["x"] - start["x"] for a in frames), 4),
                    pmax=round(max(a["x"] - start["x"] for a in frames), 4),
                    walk_first=int(run[0] + 1) if len(run) else None,
                    speed=round(float(np.mean(np.abs(delta[run]))), 2) if len(run) >= 5 else None,
                    warning=warn,
                    cast=cast or None,
                    interval=cast - warn if warn and cast else None,
                    dx=f[warn][2] if warn else None,
                    pre=f[warn - 1][2] if warn else None,
                    post=f[warn + 1][2] if warn and len(f) > warn + 1 else None,
                )
            )
    csvout(dest / "walk-fit.csv", stats)
    return stats


def scene(t, stream=0, mode="fit"):
    z = t["seed"]
    cfg = read(CFG / "rooms.json")[str(z)]
    rng = random.Random(stream)
    positions = cfg["x"]
    delay = cfg["delay"]
    speeds = cfg["speed"]
    if z == 694 and stream % 2:
        delay = cfg["alternate"]
    actors = [
        dict(
            id=i + 1,
            x=x,
            face=-1 if x > 0 else 1,
            goal=int(i < 3),
            delay=d,
            awake=1,
            speed=rng.randrange(47, 59) if stream else v,
        )
        for i, (x, d, v) in enumerate(zip(positions, delay, speeds, strict=True))
    ]
    if mode == "reference":
        for a in actors:
            a.update(awake=0, delay=0, speed=53)
    return dict(
        actors=actors,
        origin=cfg["origin"],
        bounds=cfg["bounds"],
        keys=t["keys"],
        rng=stream * 19 + 1,
        reach=1600 if mode == "fit" else 1510,
        offset=-67 if mode == "fit" else 0,
    )


if __name__ == "__main__":
    for r in calibrate(OUT):
        if r["probe"] in (0, 1, 4, 7) and r["slot"] < 5:
            print(*r.values())
