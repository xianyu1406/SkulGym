"""Offline timing tests. The first observation pass is causal; label assignment is separate."""

from common56 import *
from risk56 import predict
from concurrent.futures import ProcessPoolExecutor
from statistics import median


def feature(s):
    height = surface(s)
    airborne = not s["grounded"] and s["vy"] < 0
    falling = (
        airborne
        and height is not None
        and any(-0.9 <= predict(s, k)[1] - height <= 0.9 for k in range(9, 21))
    )
    return int(airborne), int(falling)


def project(job):
    case, targets = job
    f = V55 / case["phase"] / case["file"]
    observed = []
    events = []
    decisions = []
    drops = []
    dash = []
    meta = {k: case[k] for k in ("phase", "id", "arm", "start")}
    for q in stream(f):
        typ = q["kind"]
        if typ == "intro":
            continue
        if typ == "decision":
            if s["blocked"] or q["task"] == "transition":
                continue
            t = q["t"]
            air, landing = feature(s)
            decisions.append(
                dict(
                    t=t,
                    air=air,
                    landing=landing,
                    drop=int(landing and last_floor is not None and surface(s) < last_floor - 0.9),
                    intent=q["code"],
                    guard=q.get("defense"),
                    nav=q["nav"],
                    lock=s["motionClip"],
                    ready=int(s["dashReady"]),
                    cd=s["dashCd"],
                    frame=s["frame"],
                )
            )
            continue
        if "state" not in q:
            continue
        s = q["state"]
        if typ == "spawn":
            last_floor = None
        if s["grounded"]:
            last_floor = s["footY"]
        observed.append(
            (
                s["footX"],
                s["footY"],
                s["vx"],
                s["vy"],
                surface(s),
                s["grounded"],
                s["airJumpCount"],
                s["dashReady"],
                s["evasion"],
                s["motionClip"],
                s["rays"][0],
                s["rays"][8],
                q.get("key"),
                q.get("dash"),
                s["held"],
                s["ceiling"],
            )
        )
    first = [int(e["tick"]) for e in targets if not e["previous"]]
    cues = []
    for key in ("air", "landing", "drop"):
        times = [v["t"] for v in decisions if v[key]]
        detected = sum(any(9 <= t - j <= 20 for j in times) for t in first)
        miss = sum(
            j + 20 < len(observed) and not any(0 < t - j <= 20 for t in first) for j in times
        )
        cues.append(
            meta
            | dict(
                method=key,
                first=len(first),
                detected=detected,
                alerts=len(times),
                empty=miss,
                decisions=len(decisions),
            )
        )
    for d in decisions:
        t = d["t"]
        frames = observed[t + 1 : t + 5]
        if 6 <= d["intent"] <= 8:
            dash.append(
                meta
                | d
                | dict(
                    received=int(bool(frames and frames[0][14] == wire54(d["intent"]))),
                    started=int(any(r[13] for r in frames)),
                    evasion=int(any(r[8] for r in frames)),
                )
            )
        if d["intent"] == 96:
            x, y = observed[t][:2]
            g = next(
                (
                    i
                    for i, w in enumerate(observed[t + 3 : t + 93], 3)
                    if w[5] and any(not a[5] for a in observed[t + 1 : t + i])
                ),
                None,
            )
            end = observed[min(t + (g or 90), len(observed) - 1)]
            drops.append(
                meta
                | d
                | dict(
                    x=x,
                    y=y,
                    landed=g,
                    dx=end[0] - x,
                    dy=end[1] - y,
                    down=int(bool(g and end[1] < y - 0.6)),
                    ceiling=int(any(a[15] for a in observed[t + 1 : t + 61])),
                )
            )
        if not d["air"]:
            continue
        x, y, vx, vy, ground, _, jumps, ready, evade, mode, right, left = observed[t][:12]
        if ground is None:
            continue
        label = next(
            (
                q
                for q in targets
                if q["previous"]
                and 9 <= int(q["tick"]) - t <= 20
                and q["fall"] == "1"
                and int(q["previous"]) <= t
            ),
            None,
        )
        if not d["landing"] and not label:
            continue
        w = min(20, len(observed) - t - 1)
        if w < 9:
            continue
        roll = observed[t + 1 : t + w + 1]
        # Compare full resolution of a free-fall segment only until the first external impulse.
        err = []
        xerr = []
        last = vy
        for n, r in enumerate(roll, 1):
            if r[5] or r[13] or r[6] != jumps or r[15] or r[3] > last + 0.001:
                break
            err.append(abs(r[1] - (y + n * vy / 60 - n * (n + 1) / 180)))
            xerr.append(abs(r[0] - (x + n * vx / 60)))
            last = r[3]
        if len(err) >= 8:
            events.append(
                meta
                | d
                | dict(
                    x=x,
                    y=y,
                    vx=vx,
                    vy=vy,
                    ground=ground,
                    left=left,
                    right=right,
                    jumps=jumps,
                    evade=int(evade),
                    length=len(err),
                    mae=sum(err) / len(err),
                    max_y=max(err),
                    max_x=max(xerr),
                    recurrent=int(label is not None),
                    fall_hp=number(label, "damage") if label else 0,
                    offset=number(label, "y") - number(label, "floor")
                    if label and label["floor"]
                    else None,
                    lead=int(label["tick"]) - t if label else None,
                    source=label["uid"] if label else None,
                    mask=typed([q[12] for q in roll]),
                )
            )
    return cues, events, drops, dash


def number(d, k):
    return float(d[k] or 0)


def build(dest):
    events = csvread(dest / "unbound.csv")
    by = defaultdict(list)
    for q in events:
        by[q["phase"], q["id"]].append(q)
    cases = [q for q in csvread(V55 / "results/episodes.csv") if q["phase"] in ("S1", "N", "F")]
    jobs = [(t, by[t["phase"], t["id"]]) for t in cases]
    output = [[] for _ in range(4)]
    with ProcessPoolExecutor(max_workers=3) as pool:
        for items in pool.map(project, jobs):
            for acc, row in zip(output, items):
                acc.extend(row)
    for name, rows in zip(("first-cues", "ballistic", "drops", "dash-edges"), output):
        csvout(dest / (name + ".csv"), rows)
        print(name, len(rows))
    for tag, part in group(output[0], "method"):
        print(
            tag,
            *[
                sum(r[k] for r in part)
                for k in ("first", "detected", "alerts", "empty", "decisions")
            ],
        )
    for tag, part in group(output[1], "recurrent"):
        print(
            tag,
            len(part),
            np.median([q["mae"] for q in part]),
            np.percentile([q["max_y"] for q in part], 95),
        )


if __name__ == "__main__":
    build(OUT / "history")
