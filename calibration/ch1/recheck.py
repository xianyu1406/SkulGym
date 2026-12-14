"""Offline rerun against each recorded observation. The frozen source directory
takes precedence over current research sources. No live client or GPU is required.
"""

from basech import *
import argparse, subprocess, concurrent.futures
from independent import health, check_close


def normalized(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def footprint(name):
    db = getdata(name)
    q = read(lockfile(name))
    assert q["name"] == name and db["lock"] == sha(lockfile(name))
    verify(q["dependencies"])
    verify(q["files"])
    for meta in db["launches"]:
        assert meta.get("isolated") and all(
            meta.get(f) for f in ("removed", "matched", "save_unchanged", "game_exited")
        )
    assert len(q["plan"]) == len(db["trials"])
    for i, (t, v) in enumerate(zip(db["trials"], q["plan"])):
        assert t["id"] == i and all(t[k] == a for k, a in v.items())
        if t["sha256"]:
            assert t["sha256"] == sha(batch(name) / t["file"])
    return q, db


def replay(name, ids=None):
    q, db = footprint(name)
    src = LOG / "versions" / name / "calibration/ch1"
    sys.path.insert(0, str(src))
    sys.modules.pop("basech", None)
    import basech as captured

    assert Path(captured.__file__).resolve().parent == src.resolve()
    chapter = q["kind"] in ("chapter-dev", "chapter-eval", "boss-dev")
    if chapter:
        from chapter import Director as policy
    elif q["kind"] != "survey":
        import brain

        assert Path(brain.__file__).resolve().parent == src.resolve()
        policy = brain.make_runner
    totals = Counter()
    for t in db["trials"]:
        i = t["id"]
        if ids is not None and i not in ids:
            continue
        totals["trials"] += 1
        if t["status"] in ("technical", "map_mismatch"):
            totals["exceptions"] += 1
            continue
        action = None
        finished = None
        in_game = False
        for r in stream(batch(name) / t["file"]):
            k = r["kind"]
            if k == "intro":
                continue
            if k == "spawn":
                assert r["state"]["seed"] == t["seed"] and not in_game
                if q["kind"] == "survey":
                    initial(r["state"])
                    assert t["status"] == "seen"
                    continue
                if chapter:
                    d = policy(r["state"], t)
                else:
                    d = policy(t["arm"], r["state"], t["need"], t["limit"])
                in_game = True
            elif k == "decision":
                assert not finished and action is None
                v, action = d.select()
                old = {k: w for k, w in r.items() if k != "kind"}
                assert normalized(v) == normalized(old), (
                    name,
                    i,
                    d.t,
                    "decision",
                    [
                        (key, v.get(key), old.get(key))
                        for key in v
                        if normalized(v.get(key)) != normalized(old.get(key))
                    ][:1],
                )
                totals["choices"] += 1
            elif k == "frame":
                assert not finished
                if action is None:
                    decision, action = d.select()
                    assert decision is None
                assert r["key"] == action
                ev, finished = d.tick(action, r["state"])
                assert all(ev[key] == r[key] for key in ev), (name, i, d.t, "receipt")
                action = None
                totals["ticks"] += 1
            else:
                raise ValueError(k)
        if in_game:
            assert finished == t["status"] and d.t == t["frames"]
            for k, v in d.summary().items():
                assert normalized(v) == normalized(t[k]), (name, i, k)
            totals["verified"] += 1
    return dict(name=name, **totals)


def historical():
    old = read(LOG / "baseline.json")
    assert len(old) == 11386
    for path, h in old.items():
        assert fingerprint(ROOT / path) == h, path
    groups = defaultdict(dict)
    for r in csvread(PREV / "history/adjustments.csv"):
        groups[r["phase"], int(r["id"])][int(r["tick"])] = r
    total = Counter()
    for (phase, i), changes in groups.items():
        task = old_trials(phase)[i]
        tick = 0
        for row in stream(V55 / phase / task["file"]):
            if row["kind"] == "spawn":
                prev = row["state"]
            if row["kind"] != "frame":
                continue
            tick += 1
            if tick in changes:
                a = changes[tick]
                charge, _, _, _ = health(prev, row["state"])
                check_close(a["pre"], prev["hp"])
                check_close(a["end"], row["state"]["hp"])
                check_close(a["original_loss"], row["loss"])
                check_close(a["original_heal"], row["heal"])
                check_close(charge["loss"], a["damage"])
                check_close(charge["heal"], a["heal"])
                for k in ("shield", "overflow"):
                    check_close(a[k], charge[k])
                    total[k] += charge[k]
                total["cases"] += 1
                total["lethal_count"] += charge["overflow"] > 0
                total["shield_count"] += charge["shield"] > 0
                check_close(charge["unresolved"], 0)
            if tick >= max(changes):
                break
            prev = row["state"]
    assert total == Counter(cases=38, shield=42.0, overflow=141.0, lethal_count=29, shield_count=9)
    print(
        "Retained original inventory",
        len(old),
        "and corrected event frames",
        dict(total),
        flush=True,
    )


def one(p):
    x = subprocess.check_output(
        [sys.executable, "-B", "-u", str(Path(__file__).resolve()), "--one", p],
        cwd=ROOT,
        env=dict(
            os.environ, PYTHONPATH="", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONUTF8="1"
        ),
        encoding="utf8",
    )
    return json.loads(x)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = argparse.ArgumentParser()
    p.add_argument("--one")
    p.add_argument("--ids", nargs="+", type=int)
    p.add_argument("--history", action="store_true")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--panels", nargs="+")
    args = p.parse_args()
    if args.one:
        print(typed(replay(args.one, args.ids)))
        return
    if args.history:
        historical()
    if args.panels:
        names = args.panels
        if names == ["all"]:
            names = [q.stem for q in sorted(ORDER.glob("*.json"))]
        total = Counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            for x in pool.map(one, names):
                print(typed(x), flush=True)
                for key, v in x.items():
                    if key != "name":
                        total[key] += v
        print("Frozen observation replay verified", dict(total), flush=True)


if __name__ == "__main__":
    main()
