"""Training labels are constructed only after assigning entire map families to folds.
Retain the logged consequence of the behavior policy. Not a counterfactual safety oracle.
"""

from basech import *
from contact_features import row
from concurrent.futures import ProcessPoolExecutor
from collections import deque


def stage(label):
    # No labels or results enter this bisection.
    return int.from_bytes(hashlib.sha256(("cohort-v1/" + label).encode()).digest()[:8], "big") % 10


def extract(job):
    n, i, group, ok = job
    p = batch(n) / f"{i:04d}.jsonl.gz"
    seq = []
    labels = []
    stats = []
    window = deque()
    tick = 0
    s = None
    active = None
    last_room = None
    for e in stream(p):
        k = e["kind"]
        if k == "spawn":
            s = e["state"]
            continue
        if k == "decision":
            if s["room"] != last_room:
                window.clear()
                last_room = s["room"]
            if (
                e["task"] == "fight"
                and s["map"] in ok
                and not s["blocked"]
                and s["enemyCount"] > 0
                and s["motionClip"] != "Dash"
                and max([0] + [q["maxhp"] for q in entities(s) if q["maxhp"] < 2900]) < 340
            ):
                record = dict(
                    begin=tick,
                    room=s["room"],
                    layout=s["map"],
                    x=row(s),
                    close=False,
                    soon=False,
                    hp=0.0,
                    hit=False,
                    dash=False,
                    flag=int(
                        bool(
                            e.get("impact")
                            or 0 < (e.get("eta") or 0) < 12
                            or any(x["eta"] <= 10 for x in e.get("proactive", []))
                        )
                    ),
                    key=e["code"],
                    legal=bool(s["dashReady"]),
                    cast=s["motionClip"] == "Skill",
                )
                window.append(record)
        if k != "frame":
            continue
        tick += 1
        s = e["state"]
        if e["transition"]:
            window.clear()
            continue
        hit = any(
            x["damage"] > 0 or x["absorbed"] > 0 or x["evaded"] for x in e["ledger"]["contacts"]
        )
        if hit or e["dash"]:
            for w in window:
                age = tick - w["begin"]
                if hit and 2 <= age <= 11:
                    w["close"] = True
                    w["hp"] += e["loss"]
                if hit and 12 <= age <= 25:
                    w["soon"] = True
                if age <= 4 and e["dash"]:
                    w["dash"] = True
        if window and tick - window[0]["begin"] >= 25:
            w = window.popleft()
            seq.append(w["x"])
            labels.append([int(w["close"]), int(w["soon"])])
            stats.append(
                [
                    stage(w["layout"]),
                    w["begin"],
                    w["room"],
                    w["flag"],
                    w["key"],
                    w["legal"],
                    w["cast"],
                    w["dash"],
                    w["hp"],
                ]
            )
    return (
        np.asarray(seq, np.float32),
        np.asarray(labels, np.float32),
        np.asarray(stats, np.float32),
    )


def gather(tag):
    # All records were closed and available before the first independent
    # whole-chapter evaluation. No formal evaluation opening may enter this list.
    families = [f"{i:02d}(Clone)" for i in range(35)]
    names = ["dev01", "dev02", "dev03", "gate01", "gate02", "gate03"] + [
        f"chap{i:02d}" for i in range(1, 10)
    ]
    dest = LOG / "contact" / tag
    dest.mkdir(exist_ok=True, parents=True)
    plan = []
    for n in names:
        q = read(lockfile(n))
        m = getdata(n)
        assert q["kind"] in ("confirm", "chapter-dev", "gate") and len(q["plan"]) == len(
            m["trials"]
        )
        for r in m["trials"]:
            if r["status"] not in ("technical", "map_mismatch"):
                plan.append((n, r["id"], q["kind"], families))
    cfg = dict(
        names=names,
        versions={n: sha(batch(n) / "session.json") for n in names},
        folds={k: stage(k) for k in families},
        ids=[[n, i] for n, i, _, _ in plan],
        files=manifest([BASE / "contact_data.py", BASE / "contact_features.py"]),
        description="Only pre-existing development movement and ordinary room histories. First 7 folds for training, 7 validation, 8–9 offline test. Transition-censored windows dropped.",
    )
    if not (dest / "split.json").exists():
        seal(dest / "split.json", cfg)
    else:
        assert read(dest / "split.json") == cfg
    with ProcessPoolExecutor(max_workers=2) as pool:
        for number in range(0, len(plan), 30):
            f = dest / f"part-{number:04d}.npz"
            if f.exists():
                continue
            groups = list(pool.map(extract, plan[number : number + 30]))
            tick = [(number + i, v) for i, v in enumerate(groups) if len(v[0])]
            if not tick:
                continue
            x, y, info = [np.concatenate([v[j] for _, v in tick]) for j in range(3)]
            ids = np.concatenate([np.full(len(v[0]), i, np.int32) for i, v in tick])
            q = dest / "chunk.partial"
            with q.open("wb") as handle:
                np.savez_compressed(handle, x=x, y=y, info=info, ids=ids)
            q.replace(f)
            print(number, len(y), y.sum(axis=0), flush=True)
    write(dest / "corpus.json", {f.name: sha(f) for f in sorted(dest.glob("part-*.npz"))})


if __name__ == "__main__":
    gather(sys.argv[1])
