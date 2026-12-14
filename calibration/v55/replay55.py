"""Local-only forensic viewer. Independently compressed episodes, no assets or game needed."""

from common55 import *
import base64
from score55 import data_for, LIVE, aggregate


def digest_pose(s):
    entities_now = [
        [
            q["uid"],
            round(q["x"], 3),
            round(q["y"], 3),
            q["hp"],
            q["kind"],
            q["face"],
            q["clip"],
            round(q["age"], 3),
        ]
        for q in entities(s)
    ]
    objects = [
        [
            o["category"],
            round(o["x"], 3),
            round(o["y"], 3),
            int(o["active"]),
            int(o["interactive"]),
            int(o["popup"]),
            o["name"].split("/")[1] if o["category"] == "DroppedGear" else "",
        ]
        for o in obj(s)
    ]
    shots = [
        [round(o["x"], 3), round(o["y"], 3), o.get("vx") or 0, o.get("vy") or 0] for o in s["orbs"]
    ]
    return [
        round(s["footX"], 3),
        round(s["footY"], 3),
        s["hp"],
        s["gold"],
        s["items"],
        s["facing"],
        round(s["dashCd"] * 42),
        s["motionClip"],
        int(s["grounded"]),
        int(s["evasion"]),
        int(s["cleared"]),
        s["enemyCount"],
        s["map"],
        entities_now,
        objects,
        shots,
        [round(y, 2) for y in s["rays"]],
        s["held"],
        s.get("localSurface", []) if s["frame"] % 4 == 0 else [],
        s["skull"],
    ]


def compact(d):
    data = {
        k: d.get(k)
        for k in (
            "t",
            "task",
            "nav",
            "low",
            "base",
            "code",
            "slot",
            "other",
            "stage",
            "wave",
            "return_from",
            "defense",
            "zero",
            "confirmed",
            "eta",
            "impact",
            "gear",
        )
    }
    if d.get("object"):
        data["goal"] = [d["object"]["x"], d["object"]["y"]]
    p = d.get("path") or {}
    data["aim"] = p.get("aim")
    data["method"] = p.get("method", p.get("move", ""))
    data["path"] = p.get("points", [])
    data["candidates"] = [
        [q["uid"], q["kind"], q["value"], q["gap"], q["eta"], q["cost"], q["valid"]]
        for q in d.get("candidates", [])
    ]
    return data


def package(phase, t, rows, markers):
    spawn, turns, frames = data_for(phase, t)
    decisions = list(map(compact, turns.values()))
    data = [[digest_pose(spawn), 0, 0, -1, 0, 0, ""]]
    total = 0
    heal = 0
    n = -1
    fo = ""
    last = 0
    events = []
    for v in markers:
        if v["kind"] != "spawn" or not events:
            events.append([int(v["t"]), v["kind"], v.get("value") or v.get("detail") or ""])
    tags = set()
    for r in rows:
        if int(r["gear_ok"]):
            tags.add("equip")
        if int(r["coin_ok"]):
            tags.add("gold")
        if int(r["revoked"]):
            tags.add("wave")
        if int(r["interrupts"]):
            tags.add("safety")
        if int(r["stuck"]):
            tags.add("stuck")
        if int(r["success"]):
            tags.add("pass")
        if int(r["detours"]):
            tags.add("route")
        if int(r["level"]) == 2:
            tags.add("two")
    passed = t["status"] == "passed" and all(int(r["success"]) for r in rows)
    if not passed:
        tags.add("failure")
    for j, f in frames:
        if j - 1 in turns:
            n += 1
            q = turns[j - 1]
            if q.get("landing"):
                land = q["landing"]
                label = (
                    "blocked_edge" if land["disabled"] else "no_gain" if land["failed"] else "land"
                )
                if label != "land" or land["method"] != "direct":
                    events.append([j - 1, label, land["method"]])
            if q.get("defense") not in ("none", None) and j - last > 12:
                events.append([j - 1, "defend", q["defense"]])
                last = j
            if q.get("return_from") and q.get("return_from") == q["task"]:
                events.append([j - 1, "resume", q["task"]])
        total += f["loss"]
        heal += f["heal"]
        if f["loss"]:
            fo = ", ".join(z[4] for z in f["incoming"] if z[1])
        if f.get("responsive"):
            events.append([j, "respond", ""])
        data.append([digest_pose(f["state"]), total, heal, n, f["key"], f["dealt"], fo])
    events.sort(key=lambda item: item[0])
    info = dict(
        phase=phase,
        id=t["id"],
        room=t["map"],
        seed=t["seed"],
        arm=t["arm"],
        status=t["status"] if passed or t["status"] != "passed" else "invalid",
        loss=total,
        hp=data[-1][0][2],
        tags=sorted(tags),
        n=len(frames),
    )
    payload = dict(
        data=data,
        d=decisions,
        e=events,
        err=t.get("error", ""),
        summary=[
            {
                k: r.get(k)
                for k in (
                    "level",
                    "room",
                    "success",
                    "failure",
                    "result",
                    "reward_grade",
                    "loss",
                    "heal",
                    "exit_hp",
                    "longest_gap",
                    "gear",
                    "gold_net",
                )
            }
            for r in rows
        ],
    )
    raw = base64.b64encode(gzip.compress(say(payload).encode(), compresslevel=3, mtime=0)).decode(
        "ascii"
    )
    return info, raw


def encode_job(job):
    return package(*job)


def render(out, phases=LIVE, filename="replay.html", select=None):
    a, b = (PKG / "view55.html").read_text("utf8").split("/*PAYLOAD*/")
    rows = defaultdict(list)
    markers = defaultdict(list)
    for v in csvread(out / "rooms.csv"):
        rows[v["phase"], int(v["id"])].append(v)
    for v in csvread(out / "milestones.csv"):
        markers[v["phase"], int(v["id"])].append(v)
    catalog = []
    from concurrent.futures import ProcessPoolExecutor

    with (
        (out / filename).open("w", encoding="utf8", newline="\n") as g,
        ProcessPoolExecutor(max_workers=3) as workers,
    ):
        g.write(a)
        for name in phases:
            jobs = []
            for t in trials(name):
                if select is not None and (name, t["id"]) not in select:
                    continue
                c = (name, t["id"])
                jobs.append((name, t, rows[c], markers[c]))
            for info, raw in workers.map(encode_job, jobs):
                if catalog:
                    g.write(",\n")
                g.write('"' + raw + '"')
                catalog.append(info)
        g.write(b.replace("/*LIST*/", say(catalog)))
    if not select:
        csvout(out / "replay-index.csv", catalog)
    print("viewer", len(catalog), "episodes", sum(v["n"] for v in catalog), "frames", flush=True)


if __name__ == "__main__":
    render(OUT / "results")
