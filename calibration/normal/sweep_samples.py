"""Build offline counterfactual overlap labels on recorded attack paths.
Uses measured visible observations as features and native sweeps as future
labels only. Does not simulate an enemy reaction or assert an alternative win.
"""

from basech import *
from cast_data import fold
from sweep_space import History, ACTIONS, ENDS
from disc_path import SHIFTS
from control55 import observed
from control_replay import hide
from collections import defaultdict, deque
import numpy as np


def slate():
    for name in sorted(ORDER.glob("n*.json")):
        n = name.stem
        state = read(batch(n) / "session.json")
        r = read(name)
        if not state.get("finished") or r["kind"] != "chapter-dev":
            continue
        assert state["lock"] == sha(name)
        check(state)
        for u in state["trials"]:
            zones = [z["room"] for z in u.get("regions", []) if z["kind"] == "mid"]
            if u["status"] == "technical" or not zones:
                continue
            yield dict(
                batch=n,
                id=u["id"],
                seed=u["seed"],
                fold=fold(u["seed"]),
                zones=zones,
                raw=u["sha256"],
            )


def collect(row, file):
    path = batch(row["batch"]) / f"{row['id']:04d}.jsonl.gz"
    assert sha(path) == row["raw"]
    zones = set(row["zones"])
    occupied = {
        z["start"] + 1: z["end"]
        for z in runs(row["batch"])[row["id"]]["regions"]
        if z["room"] in zones
    }
    measure = Counter()
    surface = []
    out = []
    history = None
    time = 0
    live_end = 0
    active = False
    s = None
    pending = deque()
    with gzip.open(path, "rb") as src:
        for line in src:
            if line.startswith(b'{"kind":"frame"'):
                time += 1
                if time in occupied:
                    s = None
                    history = History()
                    live_end = occupied[time]
                    pending.clear()
                    active = True
                if time > live_end:
                    active = False
                if not active:
                    continue
                frame = json.loads(line)
                before = s
                now = frame["state"]
                s = observed(hide(now))
                if not before or frame["transition"]:
                    continue
                while pending and time - pending[0][0] > ENDS[-1]:
                    pending.popleft()
                # All known rectangles in this frame are checked, including
                # separate simultaneous lobes of one move. Dedupe repeats.
                tiles = defaultdict(set)
                for v in now["events"]:
                    if v["kind"] != "sweep" or v["src"] == s["playerId"] or not v["hasBox"]:
                        continue
                    if v["key"] != "Detect" or v["shape"] != "BoxCollider2D":
                        continue
                    box = tuple(v["box"])
                    if not (0.1 < box[2] - box[0] < 38 and 0.08 < box[3] - box[1] < 15):
                        continue
                    tiles[v["src"]].add(box)
                physical = set()
                if tiles:
                    measure["box_frames"] += 1
                    for uid, area in tiles.items():
                        if any(
                            l - 0.275 < before["footX"] < r + 0.275
                            and b - 0.87 < before["footY"] < h + 0.02
                            for l, b, r, h in area
                        ):
                            physical.add(uid)
                        for start, indices in pending:
                            if uid in indices:
                                for l, b, r, h in area:
                                    surface.append((indices[uid], time - start, l, b, r, h))
                for h in frame["ledger"]["contacts"]:
                    if h["shot"] or not (h["damage"] or h["absorbed"] or h["evaded"]):
                        continue
                    measure["nonprojectile"] += 1
                    measure["covered"] += int(h["uid"] in physical)
                    measure["visible_box"] += int(h["uid"] in tiles)
                    for start, indices in pending:
                        k = indices.get(h["uid"])
                        if k is not None:
                            out[k][-1] = min(out[k][-1], time - start)
                continue
            if not active or not line.startswith(b'{"kind":"decision"'):
                continue
            d = json.loads(line)
            if d["task"] != "fight" or not s or s["blocked"]:
                continue
            assert time == d["t"]
            units = entities(s)
            by = {q["uid"]: q for q in units}
            rows = history.encode(s, time, units)
            if (
                time + ENDS[-1] > live_end
                or not s["grounded"]
                or s["motionClip"] in ("Dash", "Skill")
            ):
                continue
            indices = {}
            for uid, features, tags in rows:
                a = by[uid]
                if a["maxhp"] < 250:
                    continue
                indices[uid] = len(out)
                out.append(
                    [
                        time,
                        features,
                        tags,
                        s["footX"],
                        s["footY"],
                        a["face"],
                        s["rays"][8],
                        s["rays"][0],
                        s["rays"][4],
                        s["facing"],
                        a["dx"],
                        a["dy"],
                        uid,
                        d["code"],
                        255,
                    ]
                )
            if indices:
                pending.append((time, indices))
    if not out:
        return dict(measure=measure, n=0, sha=None)
    t, x, tags, px, py, face, left, right, ceiling, hero, dx, dy, uid, cmd, delay = map(
        np.asarray, zip(*out)
    )
    impact = np.zeros((len(x), len(ACTIONS), len(ENDS)), np.uint8)
    if surface:
        k, f, l, b, r, h = np.array(surface).T
        k = k.astype(int)
        second = np.maximum(0, f - 1).astype(int)
        walk = np.minimum(17, second) / 12
        jump = np.minimum(
            np.maximum(0, ceiling[k] - 0.48), 0.236 * second - 0.00555556 * second * (second - 1)
        )
        dash = np.asarray(SHIFTS)[second]
        level = np.searchsorted(ENDS, f)
        for action, key in enumerate(ACTIONS):
            way = (-1 if "back" in key else 1 if "front" in key else 0) * face[k]
            space = np.maximum(0, np.where(way < 0, left[k], right[k]) - 0.31)
            a = px[k] + way * np.minimum(space, (dash if key.startswith("burst") else walk))
            y = py[k] + (jump if key.startswith("jump") else 0)
            pos = (l - 0.27 < a) & (a < r + 0.27) & (b - 0.86 < y) & (y < h + 0.02)
            # Labels describe shape occupancy, even for dashes: apply
            # invulnerability only in the online action feasibility test.
            impact[k[pos], action, level[pos]] = 1
    np.savez_compressed(
        file,
        x=x.clip(-3, 3).astype(np.float32),
        time=t.astype(np.int32),
        tags=tags,
        impact=impact,
        actor=uid,
        delay=delay.astype(np.uint8),
        facing=face,
        heading=hero,
        recorded=cmd,
    )
    return dict(
        measure=measure,
        n=len(x),
        boxes=len(surface),
        positive=impact.sum((0, 1)).tolist(),
        sha=sha(file),
    )


def collect_all(label):
    dest = LOG / "sweep" / label
    runspec = list(slate())
    dest.mkdir(exist_ok=True, parents=True)
    p = dest / "plan.json"
    if not p.exists():
        seal(
            p,
            dict(
                sources=manifest([Path(__file__), BASE / "sweep_space.py", BASE / "forecast.py"]),
                epochs="whole closed development starts only",
                roles={"train": [2, 3, 4], "validation": [1], "hold": [0]},
                allocation=runspec,
                note="all mid encounters. Counterfactual geometry only on frozen actor motions. Same-fold repeated starts never treated as independent.",
            ),
        )
    plan = read(p)
    verify(plan["sources"])
    stats = []
    for spec in plan["allocation"]:
        key = spec["batch"] + "-" + str(spec["id"])
        target = dest / (key + ".npz")
        done = dest / (key + ".json")
        if not done.exists():
            assert not target.exists()
            data = collect(spec, target)
            seal(done, data)
            print(
                key,
                spec["fold"],
                data["n"],
                data.get("positive"),
                dict(data["measure"]),
                flush=True,
            )
        x = read(done)
        if x["n"]:
            assert sha(target) == x["sha"]
        stats.append(spec | x | dict(file=target.name))
    seal(dest / "index.json", stats)


if __name__ == "__main__":
    collect_all(sys.argv[1])
