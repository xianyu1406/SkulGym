"""Match visible projectiles at impact, including repeat damage from a single instance.
Exclude any player projectile, and never substitute a nearby object for an absent identifier.
"""

from basech import *
import math, zlib
from collections import defaultdict, deque


def trace(n, i):
    ticket = runs(n, False)[i]
    f = batch(n) / ticket["file"]
    assert sha(f) == ticket["sha256"]
    mid = {m["room"]: m["kind"] for m in ticket["regions"]}
    rows = []
    cohort = {}
    last = {}
    starts = {}
    q = deque(maxlen=15)
    with gzip.open(f, "rb") as stream:
        tick = 0
        prior = None
        for line in stream:
            if not line.startswith(b'{"kind":"frame"'):
                continue
            tick += 1
            s = json.loads(line) if b'"orbs":[{' in line or b'"contacts":[{' in line else None
            if not s:
                q.clear()
                prior = None
                continue
            cur = s["state"]
            if prior is not None and cur["room"] == prior["room"]:
                for hit in s["ledger"]["contacts"]:
                    uid = hit["uid"]
                    shot = hit["shot"]
                    if not shot or not (hit["evaded"] or hit["damage"] or hit["absorbed"]):
                        continue
                    p = next(
                        (v for v in prior["orbs"] if v["id"] == shot and v["src"] == uid), None
                    )
                    if not p:
                        continue
                    key = (prior["room"], shot, uid)
                    again = tick - last[key] if key in last else None
                    last[key] = tick
                    dx = p["x"] - prior["footX"]
                    dy = p["y"] - prior["footY"] - 0.5
                    first = min([t for t, shots in q if shot in shots] or [tick])
                    lead = tick - first
                    rows.append(
                        dict(
                            batch=n,
                            i=i,
                            t=tick,
                            room=prior["room"],
                            zone=mid.get(prior["room"]),
                            chapter=prior["chapter"],
                            uid=uid,
                            shot=shot,
                            tag=p["name"].split("(")[0],
                            source=cohort.get(uid),
                            w=p["w"],
                            h=p["h"],
                            dx=dx,
                            dy=dy,
                            speed=math.hypot(p["vx"], p["vy"]),
                            vx=p["vx"],
                            vy=p["vy"],
                            range=math.hypot(dx, dy),
                            observed=lead,
                            previous=again,
                            amount=hit["damage"],
                            shield=hit["absorbed"],
                            evasion=int(hit["evaded"]),
                            pose=prior["motionClip"],
                            ready=int(prior["dashReady"]),
                            ground=int(prior["grounded"]),
                        )
                    )
            if cur["orbs"]:
                cohort.update(zip(cur["enemyIds"], cur["enemyNames"]))
                q.append((tick, {p["id"] for p in cur["orbs"] if p["src"] != cur["playerId"]}))
            else:
                q.clear()
            prior = cur
    return rows


def gather(tag, refs):
    out = LOG / "orbs" / tag
    out.mkdir(exist_ok=False, parents=True)
    seal(out / "protocol.json", dict(batches=refs, tool=sha(Path(__file__))))
    rows = []
    for n in refs:
        for t in runs(n):
            if t["status"] != "technical":
                rows.extend(trace(n, t["id"]))
        print(n, len(rows), flush=True)
    csvout(out / "matches.csv", rows)
    brief = []
    for proto in sorted({a["tag"] for a in rows}):
        group = [r for r in rows if r["tag"] == proto]
        first = [r for r in group if not r["previous"]]
        brief.append(
            dict(
                name=proto,
                loss=sum(v["amount"] for v in group),
                total=len(group),
                unique=len(first),
                repeats=Counter(r["previous"] for r in group if r["previous"]).most_common(8),
                speed=np.median([v["speed"] for v in group]).item(),
                distance=np.quantile([v["range"] for v in first], [0.1, 0.5, 0.9]).tolist(),
                shield=sum(v["shield"] for v in group),
                evades=sum(v["evasion"] for v in group),
            )
        )
    brief.sort(key=lambda q: -q["loss"])
    seal(out / "summary.json", brief)
    print(brief[:3])


if __name__ == "__main__":
    gather(sys.argv[1], sys.argv[2:])
