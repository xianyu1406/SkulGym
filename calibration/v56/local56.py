"""Local evidence bank for conditional fall diagnostics. No map labels enter the forward model."""

from common56 import *
from concurrent.futures import ProcessPoolExecutor
from statistics import median
from math import sin, cos, pi


def sample(item):
    case, hits = item
    raw = V55 / case["phase"] / case["file"]
    states = []
    keys = [0]
    states_d = {}
    for q in stream(raw):
        if q["kind"] == "decision":
            states_d[q["t"]] = q["code"]
        if q["kind"] not in ("frame", "spawn"):
            continue
        states.append(q["state"])
        if q["kind"] == "frame":
            keys.append(q["key"])
    res = []
    for h in hits:
        end = int(h["tick"])
        earlier = int(h["previous"])
        past = states[earlier]
        support = surface(past)
        if support is None:
            continue
        for tick in range(max(earlier, end - 20), end - 8):
            if tick not in states_d:
                continue
            s = states[tick]
            f = surface(s)
            seq = keys[tick + 1 : end + 1]
            if s["grounded"] or s["vy"] >= 0 or s["blocked"] or f is None or abs(f - support) > 0.6:
                continue
            if s["motionClip"] or any(k not in (0, 1, 2) for k in seq):
                continue
            if any(
                r["grounded"] or r["motionClip"] or r["blocked"] or r["ceiling"]
                for r in states[tick + 1 : end]
            ):
                continue
            x = s["footX"]
            y = s["footY"]
            vy = s["vy"]
            width = end - tick
            plain = y + width * vy / 60 - width * (width + 1) / 180
            dx = []
            dy = []
            for t, k in enumerate(seq, 1):
                vy = max(-25.0, vy - 40 / 60)
                x += (1 if k == 2 else -1 if k == 1 else 0) / 12
                y += vy / 60
                dx.append(abs(x - states[tick + t]["footX"]))
                dy.append(abs(y - states[tick + t]["footY"]))
            from_x = s["footX"]
            # Use only a previously witnessed segment on the same support.
            floor_points = [from_x, past["footX"]]
            for a in states[max(0, tick - 135) : tick + 1 : 3]:
                height = surface(a)
                if height is not None and abs(height - f) < 0.18:
                    floor_points.append(a["footX"])
            foes = [a for a in entities(s) if a["hp"] >= 1]
            nearest = min(foes, key=lambda a: abs(a["dx"]) + abs(a["dy"]), default={})
            result = dict(
                phase=case["phase"],
                id=case["id"],
                tick=tick,
                contact=end,
                lead=width,
                actor=h["uid"],
                pre=earlier,
                left=s["rays"][8],
                right=s["rays"][0],
                floor=f - s["footY"],
                y0=past["footY"] - s["footY"],
                x0=past["footX"] - from_x,
                lo=min(floor_points) - from_x,
                hi=max(floor_points) - from_x,
                vy=s["vy"],
                history_hp=next(
                    (
                        float(k["amount"])
                        for k in past["events"]
                        if k["kind"] == "health"
                        and k["dst"] == past["playerId"]
                        and k["src"] == int(h["uid"])
                    ),
                    0,
                ),
                dx=nearest.get("dx", 0.0),
                dy=nearest.get("dy", 0.0),
                vx=nearest.get("vx", 0.0),
                has_foe=int(bool(nearest)),
                observed=float(h["damage"]),
                naive_error=abs(plain - states[end]["footY"]),
                x_error=max(dx),
                y_error=max(dy),
                floor_gap=abs(states[end]["footY"] - f),
                travel=states[end]["footX"] - from_x,
                keys=typed(seq),
            )
            result["eligible"] = int(
                max(dx) <= 0.06
                and max(dy) <= 0.06
                and result["floor_gap"] <= 1.05
                and result["history_hp"] > 0
                and abs(y - past["footY"]) <= 0.6
            )
            res.append(result)
            if result["eligible"]:
                break
    return res


def collect(hist, dest):
    by = defaultdict(list)
    for q in csvread(hist / "unbound.csv"):
        if q["previous"] and int(q["fall"]) and q["grounded_between"] == "True":
            by[q["phase"], q["id"]].append(q)
    items = [
        (r, by[r["phase"], r["id"]])
        for r in csvread(V55 / "results/episodes.csv")
        if r["phase"] in ("S1", "N", "F") and by[r["phase"], r["id"]]
    ]
    with ProcessPoolExecutor(max_workers=3) as pool:
        rows = [r for part in pool.map(sample, items) for r in part]
    csvout(dest / "local.csv", rows)
    print("controlled histories", len(rows), "accepted", sum(r["eligible"] for r in rows))
    for k, v in group(rows, "phase"):
        print(
            k,
            len(v),
            sum(q["eligible"] for q in v),
            *[
                round(float(np.mean([q[c] for q in v])), 4)
                for c in ("naive_error", "y_error", "x_error")
            ],
        )


if __name__ == "__main__":
    collect(OUT / "history", OUT)
