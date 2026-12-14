"""Stream V5.3 data one trial at a time. Write sufficient evidence for repeated comparisons."""

from common53 import *
from score53 import score, actors
from flight53 import parse
from audit52 import danger
from score52 import world


def portable(x):
    return json.dumps(
        x, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=lambda v: v.item()
    )


def sessions(phase, limit=None):
    root = OUT / phase
    meta = read(root / "session.json")
    if not limit:
        check(meta)
    order = read(OUT / (phase + "-order.json"))
    if phase in ("exam", "timing", "follow", "supplement"):
        seal = OUT / (phase + "-lock.json")
        assert sha(seal) == meta["lock"]
        verify(read(seal)["files"])
    if not limit:
        assert len(meta["trials"]) == len(order)
    for i, t in enumerate(meta["trials"][:limit]):
        assert all(t[k] == v for k, v in order[i].items())
        assert t["id"] == i and sha(root / t["file"]) == t["sha256"]
        yield t


def trail(t, phase, tape, events, ballistic):
    data = list(stream(OUT / phase / t["file"]))
    states, z, tracks, hits, starts = parse(t, data)
    origin = states[0]["x"]
    ids = t["ids"]
    allshots = {}
    arcs = []
    keeper_by_id = {}
    names = {}
    kept = set()
    for i, s in enumerate(states):
        names.update(zip(s["enemyIds"], s["enemyNames"]))
        for who in keepers(s):
            x, y, f, clip, p = loc(s, who)
            keeper_by_id[who] = [
                round(x - origin, 5),
                round(y - s["footY"], 5),
                f,
                clip,
                round(p, 5),
            ]
        for evt in s["events"]:
            if evt["kind"] == "fire" and names.get(evt["src"]) == "ForestKeeper":
                allshots[(evt["src"], evt["shot"])] = i
        if i < z:
            continue
        positions = []
        for o in s["orbs"]:
            u = o["src"]
            if names.get(u) != "ForestKeeper":
                continue
            positions.append(
                [
                    u,
                    o["id"],
                    round(o["x"] - origin, 5),
                    round(o["y"] - s["footY"], 5),
                    round(o["vx"], 7),
                    round(o["vy"], 7),
                ]
            )
        arcs.append(
            dict(
                positions=positions,
                casters=[[u, *q] for u, q in keeper_by_id.items() if u in s["enemyIds"]],
                foot=round(s["footX"] - origin, 5),
                width=s["halfWidth"],
                height=s["bodyHeight"],
                grounded=s["grounded"],
            )
        )
    for (u, shot, g), track in tracks.items():
        for j, o in track["values"]:
            s = states[j]
            if u in s["enemyIds"]:
                x, y, side, clip, age = loc(s, u)
            else:
                x = y = side = clip = age = None
            ballistic.writerow(
                [
                    phase,
                    t["id"],
                    j - z,
                    u,
                    shot,
                    g,
                    track["move"],
                    track["issued"] - z if track["issued"] is not None else None,
                    x,
                    y,
                    y - s["footY"] if y != None else None,
                    side,
                    clip,
                    age,
                    o["x"],
                    o["y"],
                    o["vx"],
                    o["vy"],
                    o["x"] - s["footX"],
                    o["y"] - s["footY"],
                    o["w"],
                    o["h"],
                    int(not (o["w"] and o["h"])),
                    int(u in s["enemyIds"]),
                    int(j == track["values"][-1][0] and j < len(states) - 1),
                ]
            )
    if not tape:
        return None
    fs = tape["frames"]
    assert len(fs) + 1 == len(arcs)
    enc = []
    for d in tape["decisions"]:
        enc.append(
            {
                k: d[k]
                for k in (
                    "t",
                    "code",
                    "original",
                    "eta",
                    "slot",
                    "other",
                    "choice",
                    "changed",
                    "safe_left",
                    "safe_right",
                    "watch",
                )
            }
        )
    for j, v in enumerate([tape["initial"], *fs]):
        v["arc"] = arcs[j]
    start = states[0]
    return dict(
        phase=phase,
        id=t["id"],
        seed=t["seed"],
        name=t["name"],
        rep=t["rep"],
        arm=t["arm"],
        lead=t["lead"],
        ids=ids,
        origin=origin,
        spawn=[round(loc(start, u)[0] - origin, 5) for u in ids],
        start=tape["initial"],
        frames=fs,
        decisions=enc,
        prep=tape["prep"][-32:],
        triggers=[
            dict(
                x=round(e["x"] - origin, 5),
                owner=e["src"],
                tick=i - z,
                kind=e["kind"],
                move=e["move"],
            )
            for i, s in enumerate(states)
            for e in s["events"]
            if names.get(e["src"]) == "ForestKeeper"
            and e["clip"] == "Attack_Range"
            and e["kind"] in ("start", "fire", "end")
        ],
    )


def raw(out, phases, limit=None):
    out.mkdir(exist_ok=True, parents=True)
    raw = []
    all_rows = []
    events = []
    projectiles = []
    alerts = []
    decisions = []
    continuations = []
    nets = actors(True)
    with (
        gzip.open(
            out / "live.jsonl.gz", "wt", encoding="utf8", compresslevel=3, newline="\n"
        ) as log,
        gzip.open(out / "projectile-frames.csv.gz", "wt", encoding="utf-8-sig", newline="") as f,
    ):
        writer = csv.writer(f)
        writer.writerow(
            "phase trial tick owner shot generation move fire owner_x owner_y height face animation progress x y vx vy dx dy w h unknown_box owner_visible final_observation_before_disappearance".split()
        )
        for phase in phases:
            for t in sessions(phase, limit):
                m, d, o, w, c, a, tape = score(phase, t, nets)
                raw.append(
                    {
                        k: v
                        for k, v in (dict(phase=phase) | t).items()
                        if k
                        in "phase name arm id rep seed map count group status file sha256 error lead frames loss hash".split()
                    }
                )
                all_rows.append(m)
                events.extend(d)
                projectiles.extend(o)
                alerts.extend(w)
                decisions.extend(c)
                continuations.extend(a)
                trajectory = trail(t, phase, tape, d, writer)
                if trajectory:
                    log.write(portable(trajectory) + "\n")
            print("verified", phase, len(all_rows), len(events), len(decisions), flush=True)
    for name, data in [
        ("raw-index", raw),
        ("episodes", all_rows),
        ("sources", events),
        ("shots", projectiles),
        ("windows", alerts),
        ("actions", decisions),
        ("after", continuations),
    ]:
        csvout(out / (name + ".csv"), data)
    return all_rows, events, projectiles, alerts, decisions, continuations
