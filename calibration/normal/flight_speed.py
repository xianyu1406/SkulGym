"""Local regression of next-frame travel distance from *visible* speed.
No lifetime, room, elapsed episode, actor identity or position lookup.
"""

from basech import *
from collections import defaultdict
from statistics import median
from math import hypot
from kinematic_line import trajectory


def samples(key):
    name, i = key.split("/")
    v = runs(name, False)[int(i)]
    src = batch(name) / v["file"]
    assert v["status"] not in ("active", "technical") and v["sha256"] == sha(src)
    tracks = []
    existing = {}
    with gzip.open(src, "rb") as f:
        for row in f:
            if b"CaerleonLowClassWizardProjectile" not in row or not row.startswith(
                b'{"kind":"frame"'
            ):
                continue
            s = json.loads(row)["state"]
            for q in s["orbs"]:
                if (
                    not q["name"].startswith("CaerleonLowClassWizardProjectile")
                    or q["src"] == s["playerId"]
                ):
                    continue
                k = q["id"]
                t = s["frame"]
                if k not in existing or existing[k][-1][0] != t - 1:
                    existing[k] = []
                    tracks.append(existing[k])
                existing[k].append((t, q["x"], q["y"], q["vx"], q["vy"]))
    print(key, len(tracks), sum(map(len, tracks)), flush=True)
    return tracks


def slot(speed):
    return min(180, round(speed * 500))


def table(track):
    bins = defaultdict(list)
    for seq in track:
        for a, b in zip(seq, seq[1:]):
            _, x, y, u, v = a
            speed = hypot(u, v)
            if speed < 0.0001:
                continue
            delta = hypot(b[1] - x, b[2] - y)
            next_speed = hypot(*b[-2:])
            if abs(delta - next_speed) < 0.03:
                bins[slot(speed)].append((delta, next_speed - speed))
    kept = {
        k: (round(median(v[0] for v in row), 6), round(median(v[1] for v in row), 7))
        for k, row in bins.items()
        if len(row) >= 15
    }
    assert len(kept) >= 12
    return [kept[min(kept, key=lambda j: abs(j - i))] for i in range(max(kept) + 1)]


def validate(key, params):
    tracks = samples(key)
    stats = defaultdict(list)
    for seq in tracks:
        for j, (t, x, y, u, v) in enumerate(seq):
            if hypot(u, v) < 0.0001:
                continue
            for h, e in enumerate(trajectory(u, v, params, 22), 1):
                if j + h >= len(seq):
                    break
                if h not in (4, 8, 12, 16, 22):
                    continue
                xx, yy = seq[j + h][1:3]
                stats[h].append(
                    (hypot(x + u * h - xx, y + v * h - yy), hypot(x + u * e - xx, y + v * e - yy))
                )
    for h, distances in stats.items():
        a, b = np.array(distances).T
        yield dict(
            sample=key,
            h=h,
            n=len(a),
            fixed_mean=float(a.mean()),
            fit_mean=float(b.mean()),
            fixed_p95=float(np.quantile(a, 0.95)),
            fit_p95=float(np.quantile(b, 0.95)),
        )


if __name__ == "__main__":
    folder = LOG / "defense" / sys.argv[1]
    folder.mkdir(exist_ok=False, parents=True)
    split = sys.argv.index("--check")
    fit = sys.argv[2:split]
    hold = sys.argv[split + 1 :]
    assert not set(fit) & set(hold)
    seal(
        folder / "design.json",
        dict(
            train=fit,
            probe=hold,
            script=sha(Path(__file__)),
            note="historical observations only, disjoint episode IDs; no blind gameplay claims",
        ),
    )
    params = table([tr for q in fit for tr in samples(q)])
    seal(folder / "speed.json", params)
    scores = [q for test in hold for q in validate(test, params)]
    assert scores
    csvout(folder / "errors.csv", scores)
    for q in scores:
        if q["h"] == 12:
            print(typed(q))
