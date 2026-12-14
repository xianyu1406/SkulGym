"""Join causal observations to future real contacts for offline supervision only.
Use complete consecutive episodes from immutable releases. Held-out seeds are
never included in fitting vocabularies or weights. No simulation labels.
"""

from basech import *
import numpy as np
from forecast import Context, HEADS
from collections import deque
from control55 import observed


def fold(seed):
    return int(hashlib.sha256(("cast-v1-" + str(seed)).encode()).hexdigest()[:6], 16) % 5


def collect(p, v):
    # A short past buffer links actual events, including successful evasions
    # and absorbed attacks. An actor disappearing is not evidence of contact.
    series = []
    label = []
    names = []
    time = []
    markers = []
    prior = []
    which = []
    ages = []
    actor = Context()
    pos = 0
    window = deque()
    stamped = None
    collisions = 0
    linked = 0
    exposures = 0
    signal = 0
    hitset = Counter()
    uses = 0
    zones = {z["room"]: z["kind"] for z in v.get("regions", [])}
    with gzip.open(p, "rb") as f:
        for line in f:
            if line.startswith(b'{"kind":"spawn"'):
                s = json.loads(line)["state"]
                continue
            if line.startswith(b'{"kind":"frame"'):
                raw = json.loads(line)
                s = raw["state"]
                pos += 1
                while window and pos - window[0][0] > HEADS[-1]:
                    window.popleft()
                if stamped != s["room"]:
                    actor = Context()
                    window.clear()
                    stamped = s["room"]
                for q in raw["ledger"]["contacts"]:
                    if not (q["damage"] > 0 or q["absorbed"] > 0 or q["evaded"]):
                        continue
                    if zones.get(s["room"]) not in ("combat", "mid"):
                        continue
                    collisions += 1
                    matched = False
                    for t, m in window:
                        if q["uid"] in m:
                            j = m[q["uid"]]
                            label[j] = min(label[j], pos - t)
                            if pos - t <= 4:
                                matched = True
                    if matched:
                        linked += 1
                continue
            if not line.startswith(b'{"kind":"decision"') or zones.get(s["room"]) not in (
                "combat",
                "mid",
            ):
                continue
            d = json.loads(line)
            if d["task"] != "fight" or s["blocked"] or s["dialogue"] or not s["enemyCount"]:
                continue
            assert d["t"] == pos
            obs = observed(s)
            pool = entities(obs)
            rows = actor.encode(obs, pos, pool)
            alert = {e["actor"]: e["eta"] for e in d.get("proactive", ())}
            alert.update({q["uid"]: q["eta"] for q in d.get("approaching", ())})
            if not rows:
                continue
            uses += 1
            by = {a["uid"]: a for a in pool}
            ids = {}
            for uid, features, descriptor in rows:
                j = len(series)
                series.append(features)
                label.append(255)
                names.append(descriptor)
                ids[uid] = j
                time.append(pos)
                which.append(s["room"])
                ages.append(by[uid]["age"] or 0.0)
                markers.append(uid)
                prior.append(alert.get(uid, 255))
            window.append((pos, ids))
    assert pos == v["frames"]
    return dict(
        x=np.array(series, dtype=np.float32).clip(-3.0, 3.0),
        categories=np.array(names),
        t=np.array(time, dtype=np.int32),
        room=np.array(which, dtype=np.int16),
        age=np.array(ages, dtype=np.float32),
        uid=np.array(markers, dtype=np.int64),
        delay=np.array(label, dtype=np.uint8),
        prior=np.array(prior, dtype=np.int16),
    ), dict(
        contacts=collisions,
        matched4=linked,
        rows=len(series),
        decisions=uses,
        positive10=sum(q <= 10 for q in label),
    )


def gather(name, keys):
    root = LOG / "cast" / name
    root.mkdir(parents=True, exist_ok=False)
    manifest0 = []
    for n in keys:
        base = (LOG if n.startswith("n") else ROOT / "reports-ch1") / "runs" / n
        db = read(base / "session.json")
        check(db)
        for v in db["trials"]:
            if v["status"] == "technical":
                continue
            f = base / v["file"]
            assert sha(f) == v["sha256"]
            dest = n + "-" + str(v["id"]) + ".npz"
            manifest0.append(
                dict(
                    source=str(f.relative_to(ROOT)),
                    sha=v["sha256"],
                    n=n,
                    i=v["id"],
                    seed=v["seed"],
                    fold=fold(v["seed"]),
                    file=dest,
                )
            )
    seal(
        root / "plan.json",
        dict(
            roster=manifest0,
            method="predict linked contact within horizon conditional on recorded behavior. Censored in states without observations. Not counterfactual damage.",
            windows=HEADS,
            roles=dict(train=[2, 3, 4], dev=[1], hold=[0]),
            source=manifest([Path(__file__), BASE / "forecast.py"]),
        ),
    )
    files = []
    for rec in manifest0:
        f = ROOT / rec["source"]
        v = read(f.parent / "session.json")["trials"][rec["i"]]
        data, desc = collect(f, v)
        file = root / rec["file"]
        np.savez_compressed(file, **data)
        row = rec | desc | dict(hash=sha(file))
        files.append(row)
        seal(root / (file.stem + ".json"), row)
        print(rec["n"], rec["i"], desc, flush=True)
    seal(root / "summary.json", files)
    csvout(root / "summary.csv", files)
    print(len(files), sum(v["rows"] for v in files), sum(v["positive10"] for v in files))


if __name__ == "__main__":
    gather(sys.argv[1], sys.argv[2:])
