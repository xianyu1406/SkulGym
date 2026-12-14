"""Forecast now, attach contact/HP labels after the trajectory. No action is selected from future rows."""

from common54 import *
from threat53 import arrival
from dash_study53 import CURVE
from flight53 import parse, paths


def envelopes(s, orb, key, v):
    dx, dy = orb["x"] - s["footX"], orb["y"] - s["footY"]
    step = orb["vx"]
    fall = orb["vy"]
    w, h = s["halfWidth"], s["bodyHeight"]
    clip = s["motionClip"]
    dash = clip == "Dash"
    age = max(0, min(24, round((s.get("motionTime") or 0) * 24)))
    locked = clip.startswith("Attack") and s["grounded"]
    sign = s["facing"]

    def at(t):
        return CURVE[min(23, t)] if t >= 0 else 0.0

    def path(frame, code):
        dt = frame - 1
        if dash and code < 6:
            return sign * (at(age + dt - 1) - at(age - 1))
        if 6 <= code < 9 and s["dashReady"]:
            return sign * at(dt - 1)
        if code >= 9 or locked:
            return 0.0
        if code % 3 == 0:
            return 0.0
        return (1 if code % 3 == 2 else -1) * dt / 12

    out = {}
    risk = {}
    for label, cmd in [
        ("wait", 0),
        ("walk_left", 1),
        ("walk_right", 2),
        ("dash", 6),
        ("attack", 9),
        ("planned", key),
    ]:
        for j in range(1, 13):
            if abs(dx + j * step - path(j, cmd)) <= w + 0.30 and -0.30 <= dy + j * fall <= h + 0.30:
                out[label] = j
                break
        else:
            out[label] = 0
        when = out[label]
        protected = (dash and cmd < 6 and age + when <= 13) or (
            s["dashReady"] and 6 <= cmd <= 8 and when <= 13
        )
        risk[label + "_unsafe"] = int(bool(when and not protected))
    out["static"] = arrival(dx, dy, step, fall, w, h, n=12)
    out["trend"] = arrival(dx, dy, step - v, fall, w, h, n=12)
    out["union"] = out["static"] or out["trend"]
    out["dash_union"] = out["union"] or (out["dash"] if 6 <= key < 9 else 0)
    out["motion_union"] = out["union"] or out["planned"]
    return (
        out
        | risk
        | dict(
            locked=int(locked),
            dash_age=age if dash else -1,
            can_move=int(not locked and not dash),
            progress=s["motionTime"],
        )
    )


def geometry(states, entry):
    first, xy, recorded, pred, err = paths(states, entry)
    start = entry["values"][0][0]
    p0 = next(q for j, q in entry["values"] if j == start)
    last = entry["values"][-1][0]
    actual = np.array([[s["footX"], s["footY"]] for s in states[first : last + 2]])
    pad = 0.30
    values = []
    # Candidate shape clearances for current/previous player and projectile sample order.
    for j in range(len(actual)):
        prev = actual[max(0, j - 1)]
        ball = pred[j]
        vel = np.array([p0["vx"], p0["vy"]])
        if abs(ball[0] - prev[0]) > 2.0 or abs(ball[1] - prev[1]) > 2.0:
            continue
        for lag, pos in enumerate((prev, actual[j])):
            for fraction in (0.0, 0.5, 1.0):
                x, y = ball - fraction * vel - pos
                dx = abs(x) - 0.267568
                dy = max(-y, y - 0.853918)
                values.append(
                    (first + j, lag, fraction, max(dx, dy), math.hypot(max(0, dx), max(0, dy)))
                )
    return values


def grid_prediction(vals, lag, frac, pad, shape):
    return next((q[0] for q in vals if q[1] == lag and q[2] == frac and q[shape] <= pad), None)


def fit(dest):
    # Refit solely on old trajectories, without looking at the new trial labels.
    raw = []
    for t in read(V53 / "exam/session.json")["trials"]:
        if t["seed"] != 17:
            continue
        data = list(stream(V53 / "exam" / t["file"]))
        states, zero, tracks, hits, starts = parse(t, data)
        for key, entry in tracks.items():
            if entry["values"]:
                raw.append((t["id"], key, geometry(states, entry), hits.get(key)))
    grid = []
    for lag in (0, 1):
        for frac in (0, 0.5, 1):
            for shape in (3, 4):
                for mm in range(180, 451, 10):
                    tp = fp = fn = delta = 0
                    for _, key, v, h in raw:
                        p = grid_prediction(v, lag, frac, mm / 1000, shape)
                        ok = int(p is not None and h is not None and abs(p - h) <= 2)
                        tp += ok
                        fp += int(p is not None) - ok
                        fn += int(h is not None) - ok
                        if ok:
                            delta += abs(p - h)
                    grid.append(
                        dict(
                            lag=lag, frac=frac, mm=mm, shape=shape, tp=tp, fp=fp, fn=fn, delta=delta
                        )
                    )
    best = min(grid, key=lambda r: (r["fp"] + r["fn"], r["delta"]))
    csvout(dest / "geometry.csv", grid)
    write(dest / "calibration.json", best)
    print("fit", best)
    return best


def trial(t, data, fit):
    states, zero, tracks, hits, starts = parse(t, data)
    decisions = [q for q in data if q["kind"] == "decision"]
    frames = [r for r in data if r["kind"] == "frame"]
    raw = []
    shots = []
    holds = []
    for (u, k, g), entry in tracks.items():
        if not entry["values"]:
            continue
        key = dict(
            id=t["id"], name=t["name"], arm=t["arm"], rep=t["rep"], src=u, orb=k, generation=g
        )
        seen = dict(entry["values"])
        contact = hits.get((u, k, g))
        h = contact - zero if contact is not None else None
        if h is not None and h <= 0:
            continue
        events = frames[h - 1]["contacts"] if h else []
        loss = sum(o[2] for o in events if o[0] == u and o[1] == entry["move"])
        evade = any(o[0] == u and o[3] for o in events)
        for d in decisions:
            j = d["t"]
            idx = j + zero
            if idx not in seen:
                continue
            s = states[idx]
            vx = (s["footX"] - states[idx - 4]["footX"]) / 4 if j else 0
            label = (
                "positive"
                if h and 1 <= h - j <= 12
                else "negative"
                if len(frames) - j >= 12
                else "censored"
            )
            raw.append(
                key
                | dict(
                    t=j,
                    lead=h - j if h else None,
                    label=label,
                    loss=loss,
                    actual=d["code"],
                    proposal=d["proposed"],
                    **envelopes(s, seen[idx], d["proposed"], vx),
                )
            )
        vals = geometry(states, entry)
        p = grid_prediction(vals, fit["lag"], fit["frac"], fit["mm"] / 1000, fit["shape"])
        base = grid_prediction(vals, 0, 0, 0.30, 3)
        shots.append(
            key
            | dict(
                loss=loss,
                evade=int(evade),
                contact=h,
                observed=entry["values"][0][0] - zero,
                end=entry["values"][-1][0] - zero,
                censored=int(entry["values"][-1][0] == len(states) - 1),
                base=base - zero if base else None,
                new=p - zero if p else None,
            )
        )
    for d in decisions:
        if d["cancel_risk"] or d["held"] or d["hold_cap"]:
            j = d["t"]
            span = frames[j : j + 4]
            later = next((i for i, f in enumerate(frames[j:], 1) if f["swing"]), None)
            next_hit = next(
                (i for i, f in enumerate(frames[j:], 1) if f["dealt"] and sum(f["dealt"]) > 0), None
            )
            holds.append(
                dict(
                    id=t["id"],
                    name=t["name"],
                    arm=t["arm"],
                    rep=t["rep"],
                    t=j,
                    held=d["held"],
                    capped=d["hold_cap"],
                    original=d["proposed"],
                    key=d["code"],
                    eta=d["eta"],
                    hp4=sum(f["loss"] for f in span),
                    attack4=sum(f["swing"] > 0 for f in span),
                    safe4=sum(f["state"]["evasion"] for f in span),
                    next_attack=later,
                    next_hit=next_hit,
                    later_harm=next((i for i, f in enumerate(frames[j:], 1) if f["loss"]), None),
                )
            )
    return raw, shots, holds
