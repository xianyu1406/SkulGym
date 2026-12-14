"""Estimate observable geometry on development sessions. Never use exam results to pick coefficients."""

from common53 import *
from legacy53 import lead


def load_phase(root, phase):
    m = read(root / phase / "session.json")
    check(m)
    for t in m["trials"]:
        path = root / phase / t["file"]
        assert sha(path) == t["sha256"]
        yield t, list(stream(path))


def valid(t):
    return t["status"] in ("clean", "damaged", "dead", "timeout")


def parse(t, rows):
    frames = [q["state"] for q in rows if q.get("state") and q["kind"] != "after"]
    zero = sum(r["kind"] == "prep" for r in rows)
    ids = t["ids"]
    names = {}
    launches = {}
    tracks = {}
    hits = {}
    starts = {}
    attack = {}
    for j, s in enumerate(frames):
        names.update(zip(s["enemyIds"], s["enemyNames"]))
        for ev in s["events"]:
            u = ev["src"]
            move = ev["move"]
            p = ev["shot"]
            k = (u, p)
            if names.get(u) != "ForestKeeper":
                continue
            if ev["kind"] == "start" and ev["clip"] == "Attack_Range":
                starts[u, move] = j
            if ev["kind"] == "fire":
                generation = launches[k][1] + 1 if k in launches else 0
                launches[k] = (j, generation)
                tracks[u, p, generation] = dict(
                    issued=j,
                    move=move,
                    values=[],
                    owner_x=ev["x"],
                    owner_y=ev["y"],
                    start=starts.get((u, move)),
                )
            if ev["kind"] == "health" and ev["dst"] == s["playerId"] and p:
                h = launches.get(k, (0, 0))[1]
                hits[u, p, h] = j
        for o in s["orbs"]:
            u, p = o["src"], o["id"]
            if names.get(u) != "ForestKeeper":
                continue
            z = launches.get((u, p), (None, 0))[1]
            entry = tracks.setdefault(
                (u, p, z),
                dict(
                    issued=None, move=o["move"], values=[], owner_x=None, owner_y=None, start=None
                ),
            )
            entry["values"].append((j, o))
    return frames, zero, tracks, hits, starts


def paths(states, entry):
    seen = entry["values"]
    if not seen:
        return None
    i, o = seen[0]
    last = seen[-1][0]
    epoch = np.arange(i, min(last + 2, len(states)))
    xy = np.array([[states[j]["footX"], states[j]["footY"]] for j in epoch])
    p = np.column_stack([o["x"] + (epoch - i) * o["vx"], o["y"] + (epoch - i) * o["vy"]])
    q = p.copy()
    for j, v in seen:
        q[j - i] = [v["x"], v["y"]]
    err = float(np.max(np.abs(q - p)))
    return i, xy, q, p, err


def range_check(xy, pos, lag):
    # Positive means the next sampled collision checks the previous pose.
    if lag:
        xy = xy[np.maximum(0, np.arange(len(xy)) - lag)]
    dx, dy = (pos - xy).T
    return np.maximum.reduce([abs(dx) - 0.267568, -dy, dy - 0.853918])


def fit(dest):
    count = Counter()
    raw = []
    trials = []
    fks = []
    lens = Counter()
    ticks = []
    for t, data in load_phase(V52, "exam"):
        if not valid(t) or t["seed"] != 17:
            continue
        frames, zero, tracks, hits, starts = parse(t, data)
        spawn = frames[0]
        for owner in keepers(spawn):
            x, y, _, _, _ = loc(spawn, owner)
            start = next((s for (u, m), s in starts.items() if u == owner), -1)
            dist = np.array([abs(f["footX"] - x) for f in frames])
            fks.append((dist, start))
        for k, a in tracks.items():
            path = paths(frames, a)
            if path is None:
                continue
            i, xy, q, p, err = path
            hit = hits.get(k, -1)
            n = len(a["values"])
            if hit < 0 and a["values"][-1][0] != len(frames) - 1:
                lens[n] += 1
            if a["start"] is not None:
                ticks.append(a["issued"] - a["start"])
            raw.append(
                dict(
                    id=t["id"],
                    src=k[0],
                    shot=k[1],
                    fire=a["issued"],
                    start=a["start"],
                    visible=n,
                    hit=hit,
                    err=err,
                )
            )
            for lag in (0, 1):
                d = range_check(xy, q, lag)
                trials.append((lag, i, hit, d))
    grid = []
    for lag in (0, 1):
        for r in range(100, 451, 10):
            tp = fp = fn = delta = 0
            for l, i, hit, d in trials:
                if l != lag:
                    continue
                ix = np.flatnonzero(d <= r / 1000)
                h = i + int(ix[0]) if len(ix) else -100
                matched = hit >= 0 and abs(h - hit) <= 2
                tp += int(matched)
                fp += int(h >= 0 and not matched)
                fn += int(hit >= 0 and not matched)
                if matched:
                    delta += abs(h - hit)
            grid.append(dict(lag=lag, pad=r, tp=tp, fp=fp, fn=fn, delta=delta))
    triggers = []
    for threshold in range(6250, 8301, 25):
        test = []
        for d, actual in fks:
            ix = np.flatnonzero(d <= threshold / 1000)
            test.append((int(ix[0]) if len(ix) else 9999, actual, len(d)))
        for delay in range(25, 41):
            tp = fp = fn = error = 0
            for first, actual, n in test:
                predicted = first + delay
                match = actual >= 0 and abs(actual - predicted) <= 2
                tp += int(match)
                fp += int(predicted < n and not match)
                fn += int(actual >= 0 and not match)
                error += abs(actual - predicted) if match else 0
            triggers.append(
                dict(threshold=threshold, delay=delay, tp=tp, fp=fp, fn=fn, error=error)
            )
    g = min(grid, key=lambda q: (q["fp"] + q["fn"], q["delta"]))
    h = min(triggers, key=lambda q: (q["fp"] + q["fn"], q["error"]))
    output = dict(
        geometry=g,
        activation=h,
        flight=max(lens, key=lens.get),
        fire=int(np.median(ticks)),
        max_error=max(v["err"] for v in raw),
    )
    csvout(dest / "fit-paths.csv", raw)
    csvout(dest / "fit-geometry.csv", grid)
    csvout(dest / "fit-triggers.csv", triggers)
    write(dest / "fitted.json", output)
    print(output, lens, Counter(ticks))


if __name__ == "__main__":
    fit(OUT)
