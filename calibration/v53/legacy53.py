"""Independent reconstruction. No imports from the external review code."""

from common53 import *
import statistics, zipfile


def lead(s, o, h=12, pad=0.30, trend=0):
    for j in range(1, h + 1):
        dx = (o["x"] - s["footX"]) + j * (o["vx"] - trend)
        dy = (o["y"] - s["footY"]) + j * o["vy"]
        if abs(dx) <= s["halfWidth"] + pad and -pad <= dy <= s["bodyHeight"] + pad:
            return j
    return 0


def run(dest):
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT / "SkulGym-V5.2-review.zip") as z:
        for f in (OUT / "review").glob("*.csv"):
            assert f.read_bytes() == z.read(f.name)
    reference = {(x["phase"], int(x["id"])): x for x in csvread(OUT / "review/episodes.csv")}
    episodes = []
    events = []
    windows = []
    volleys = []
    tracks = []
    melee = []
    for phase in ("exam", "timing"):
        sess = read(V52 / phase / "session.json")
        check(sess)
        verify(read(V52 / (phase + "-lock.json"))["files"])
        for t in sess["trials"]:
            ids = t["ids"]
            trial = t["id"]
            key = dict(phase=phase, id=trial, name=t["name"], arm=t["arm"], seed=t["seed"])
            fp = V52 / phase / t["file"]
            assert sha(fp) == t["sha256"]
            dead = set()
            mapping = {}
            count = Counter()
            prev = None
            visible = defaultdict(list)
            contacts = {}
            starts = {}
            shots = {}
            tick = 0
            times = []
            states = []
            strict_n = 0
            used = set()
            for row in stream(fp):
                kind = row["kind"]
                if kind == "decision":
                    assert tick == row["t"]
                    for o in prev["orbs"]:
                        if mapping.get(o["src"]) != "ForestKeeper":
                            continue
                        a = lead(prev, o)
                        trend = lead(
                            prev,
                            o,
                            trend=(prev["footX"] - states[-5]["footX"]) / 4
                            if len(states) > 4
                            else 0,
                        )
                        visible[o["src"], o["id"]].append(
                            (
                                tick,
                                a,
                                trend,
                                int(prev["dashReady"]),
                                round(42 * prev["dashCd"]),
                                o["x"] - prev["footX"],
                                o["vx"],
                            )
                        )
                    continue
                if "state" not in row:
                    continue
                s = row["state"]
                mapping.update(zip(s["enemyIds"], s["enemyNames"]))
                states.append(s)
                i = len(states) - 1
                if i == 0:
                    x0 = s["x"]
                for e in s["events"]:
                    src = e["src"]
                    if mapping.get(src) != "ForestKeeper" or e["clip"] != "Attack_Range":
                        continue
                    if e["kind"] == "start":
                        starts[src, e["move"]] = (i, abs(s["x"] - e["x"]))
                    if e["kind"] == "fire":
                        shots[src, e["shot"]] = i
                        if (src, e["move"]) not in used:
                            used.add((src, e["move"]))
                            j, d = starts.get((src, e["move"]), (None, None))
                            volleys.append(
                                key
                                | dict(
                                    src=src,
                                    start=j,
                                    fire=i,
                                    delay=i - j if j != None else None,
                                    distance=d,
                                    px=s["x"] - x0,
                                    x=e["x"] - x0,
                                    y=e["y"] - s["footY"],
                                )
                            )
                if kind == "frame":
                    tick += 1
                    strict_n += int(not dead and strict(prev, ids))
                    deaths, damage, loss = hp_events(s, ids, mapping)
                    assert (
                        abs(loss - row["loss"]) < 1e-5
                        and abs(s["taken"] - prev["taken"] - loss) < 1e-5
                    )
                    for ev in damage:
                        if ev["amount"]:
                            times.append(tick)
                            count[ev["cause"]] += ev["amount"]
                            count["stage" + str(len(dead))] += ev["amount"]
                            if ev["cause"] == "keeper":
                                contacts[ev["src"], ev["shot"]] = tick
                            events.append(key | dict(tick=tick, stage=len(dead), **ev))
                    for k in deaths:
                        if k < 3:
                            assert k not in dead
                            dead.add(k)
                prev = s
            valid = t["status"] != "invalid"
            r = reference[phase, trial]
            assert len(dead) == (3 if valid else 0)
            assert sum(
                count[a] for a in ["target", "extra", "keeper", "unknown", "other"]
            ) == float(r["loss"])
            assert strict_n == int(r["cover_frames"])
            for k in ["target", "extra", "keeper"]:
                assert count[k] == float(r[k])
            for j, p in enumerate(["before_first", "one_dead", "two_dead"]):
                assert float(r[p]) == count["stage" + str(j)]
            episodes.append(
                key
                | dict(
                    valid=int(valid),
                    first=times[0] if times else None,
                    loss=float(r["loss"]),
                    strict=strict_n,
                    sim=r["sim_cover_frames"],
                    **{
                        k: count[k]
                        for k in (
                            "target",
                            "extra",
                            "keeper",
                            "unknown",
                            "other",
                            "stage0",
                            "stage1",
                            "stage2",
                        )
                    },
                )
            )
            for a, b in visible.keys() | contacts.keys():
                q = visible[a, b]
                h = contacts.get((a, b), 0)
                alarms = [x for x in q if x[1] and (not h or x[0] < h)]
                tracks.append(
                    key
                    | dict(
                        src=a,
                        shot=b,
                        n=len(q),
                        hit=h,
                        alert=int(bool(alarms)),
                        first_lead=h - alarms[0][0] if h and alarms else None,
                        ready=int(any(o[3] and 4 <= h - o[0] <= 12 for o in alarms)),
                        warn=int(any(4 <= h - o[0] <= 12 for o in alarms)),
                    )
                )
                for step, p, tr, ready, cd, dx, v in q:
                    windows.append(
                        key
                        | dict(
                            src=a,
                            shot=b,
                            t=step,
                            eta=p,
                            trend=tr,
                            ready=ready,
                            cd=cd,
                            dx=dx,
                            vx=v,
                            label=1 if h and 0 < h - step <= 12 else 0 if tick - step >= 12 else -1,
                        )
                    )
            if t["seed"] in (17, 694):
                for j, id in enumerate(ids):
                    xs = []
                    first = None
                    for tt, v in enumerate(states):
                        if id not in v["enemyIds"]:
                            break
                        x, y, face, clip, age = loc(v, id)
                        if clip.startswith("Hit") or clip == "Attack":
                            first = tt
                            break
                        xs.append(round(1000 * (x - x0)))
                    vel = np.diff(xs)
                    run = np.flatnonzero((abs(vel) >= 46) & (abs(vel) <= 61))
                    melee.append(
                        key
                        | dict(
                            slot=j,
                            x=xs[0] if xs else None,
                            n=len(xs),
                            walk=int(run[0] + 1) if len(run) else None,
                            speed=round(float(abs(vel[run]).mean()), 2) if len(run) > 4 else None,
                            approach=xs[-1] if xs else None,
                            action=first,
                        )
                    )
    for f, a in [
        ("episodes", episodes),
        ("events", events),
        ("windows", windows),
        ("shots", sorted(tracks, key=lambda q: (q["phase"], q["id"], q["src"], q["shot"]))),
        ("volleys", volleys),
        ("patrol", melee),
    ]:
        csvout(dest / (f + ".csv"), a)
    for phase in ["exam", "timing"]:
        e = [x for x in episodes if x["phase"] == phase and x["valid"]]
        z = [x for x in tracks if x["phase"] == phase]
        w = [x for x in windows if x["phase"] == phase]
        totals = (
            len(e),
            sum(x["loss"] == 0 for x in e),
            sum(x["loss"] for x in e),
            len(z),
            sum(r["alert"] for r in z),
            sum(bool(r["hit"]) for r in z),
            sum(r["warn"] for r in z),
            sum(r["ready"] for r in z),
            sum(bool(x["eta"]) for x in w),
            sum(x["label"] == 1 and bool(x["eta"]) for x in w),
            sum(x["label"] == 1 for x in w),
        )
        print(
            phase,
            totals,
            "first lead",
            statistics.median(x["first_lead"] for x in z if x["hit"] and x["alert"]),
            flush=True,
        )
        supplied = [r for r in csvread(OUT / "review/projectiles.csv") if r["phase"] == phase]
        fake = {
            (int(r["id"]), int(r["owner"]))
            for r in supplied
            if r["kind"] == "unknown" and r["shot"] == "0" and r["seen_decisions"] == "0"
        }
        melee_keys = {
            (r["id"], r["src"])
            for r in events
            if r["phase"] == phase and r["species"] == "Ent" and r["shot"] == 0
        }
        assert fake == melee_keys
        assert {(r["id"], r["src"], r["shot"]) for r in z} == {
            (int(r["id"]), int(r["owner"]), int(r["shot"]))
            for r in supplied
            if int(r["seen_decisions"])
        }
        print("rows, observed, phantom melee", len(supplied), len(z), len(fake))
        if phase == "exam":
            assert totals == (261, 197, 448, 684, 47, 42, 42, 30, 189, 124, 126)
    print(
        Counter(
            (x["seed"], int(x["strict"] > 0), int(int(x["sim"]) > 0))
            for x in episodes
            if x["phase"] == "exam" and x["valid"] and x["sim"] != ""
        )
    )


if __name__ == "__main__":
    run(OUT / "legacy")
