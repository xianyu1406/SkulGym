"""Match public floor graphics and real damage origins without assuming
they share an identity. Analysis only. No inference of damage avoided."""

from basech import *
from journey import view, observed
from danger_floor import FloorWatch
from control_replay import hide
from collections import Counter, deque


def analyze(n, i):
    v = runs(n, False)[i]
    f = batch(n) / v["file"]
    assert sha(f) == v["sha256"]
    trail = deque(maxlen=100)
    active = {}
    seen = set()
    results = []
    predicted = Counter()
    current = None
    sensor_failures = 0
    q = FloorWatch()
    with gzip.open(f, "rb") as lines:
        for line in lines:
            if line.startswith(b'{"kind":"decision"'):
                d = json.loads(line)
                if current is None:
                    continue
                t = d["t"]
                assert t == last
                for h, r, k, dx, dy, stamp in q.warnings(observed(current), t, d["code"]):
                    r = {"thorns": "points"}.get(r, r)
                    predicted[r] += 1
                    trail.append((t, r, k, h))
            elif line.startswith(b'{"kind":"frame"'):
                e = json.loads(line)
                s = e["state"]
                last = s["frame"]
                if current is None or s["room"] != room:
                    room = s["room"]
                    trail.clear()
                    active.clear()
                    seen.clear()
                    q = FloorWatch()
                if e["transition"]:
                    current = None
                    continue
                for h in e["ledger"]["contacts"]:
                    if h["uid"] in seen or h["channel"] != "Ranged" or h["shot"]:
                        continue
                    if not (h["damage"] or h["evaded"] or h["absorbed"]):
                        continue
                    x, y = h["event_x"], h["event_y"]
                    match = [
                        (uid, a[0])
                        for uid, a in active.items()
                        if last - a[3] <= 16 and abs(x - a[1]) + abs(y - a[2]) < 0.2
                    ]
                    role = next(iter(match))[1] if len(match) == 1 else "unknown"
                    signs = [z for z in trail if 1 <= last - z[0] <= 21 and (z[2], z[1]) in match]
                    first = max((last - z[0] for z in signs), default=None)
                    results.append(
                        dict(
                            t=last,
                            room=room,
                            uid=h["uid"],
                            role=role,
                            loss=h["damage"],
                            shield=h["absorbed"],
                            avoided=h["evaded"],
                            meter_x=x,
                            meter_y=y,
                            lead=first,
                            sources=match,
                            prior=signs,
                        )
                    )
                current = view(hide(s))
                seen.update(current["enemyIds"])
                if s.get("mechanismReadFailed"):
                    sensor_failures += 1
                q.observe(current, last, e)
                for mark in current["scene_surfaces"]["marks"]:
                    if mark["role"] not in ("points", "tile"):
                        continue
                    uid = mark["id"]
                    active[uid] = (
                        mark["role"],
                        (mark["left"] + mark["right"]) / 2,
                        (mark["bottom"] + mark["top"]) / 2,
                        last,
                    )
    summary = {}
    for k in ("points", "tile", "unknown"):
        rr = [v for v in results if v["role"] == k]
        summary[k] = dict(
            contacts=len(rr),
            hits=sum(x["loss"] > 0 for x in rr),
            lost=sum(x["loss"] for x in rr),
            shield=sum(x["shield"] for x in rr),
            avoided=sum(x["avoided"] for x in rr),
            early=sum(bool(x["lead"] and x["lead"] >= 4 and x["loss"]) for x in rr),
            warnings=predicted[k],
        )
    print(n, i, summary)
    return dict(n=n, i=i, raw=sha(f), matches=results, summary=summary, errors=sensor_failures)


if __name__ == "__main__":
    dest = LOG / "defense" / sys.argv[1]
    dest.mkdir(exist_ok=False, parents=True)
    seal(
        dest / "manifest.json",
        manifest([BASE / p for p in ("floor_review.py", "danger_floor.py", "mechanisms.py")]),
    )
    for case in sys.argv[2:]:
        n, i = case.split("/")
        result = analyze(n, int(i))
        seal(dest / (n + "-" + i + ".json"), result)
