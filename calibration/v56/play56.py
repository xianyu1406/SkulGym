"""Build V5.6 replay packets from actual telemetry, with a corrected V5.5 casebook."""

from common56 import *
from replay55 import digest_pose, compact
from score56 import raw
from score55 import data_for
from ledger56 import account
from history56 import legacy_alerts
import base64
from concurrent.futures import ProcessPoolExecutor

LEGACY = [("S1", 4), ("S1", 38), ("F", 5), ("F", 8), ("F", 0), ("F", 2)]


def pack(job):
    old, p, t, rooms, markers = job
    start, ds, ff = (data_for if old else raw)(p, t)
    decisions = []
    alerts = []
    frames = []
    events = [[int(v["t"]), v["kind"], v.get("value") or v.get("detail") or ""] for v in markers]
    labels = set()
    for a in rooms:
        if int(a["success"]):
            labels.add("pass")
        if int(a["stuck"]):
            labels.add("stuck")
        if int(a["gear_ok"]):
            labels.add("equip")
        if int(a["coin_ok"]):
            labels.add("gold")
        if int(a["revoked"]):
            labels.add("wave")
        if int(a["level"]) > 1:
            labels.add("two")
        if int(a["interrupts"]):
            labels.add("safety")
    if t["status"] != "passed":
        labels.add("failure")
    prev = start
    last = ""
    los = heal = absorb = over = 0
    seen = set(start["enemyIds"])
    memory = defaultdict(list)
    last_alarm = -20
    last_change = -20
    damage = set()
    marks = []
    frames.append(
        [
            digest_pose(start),
            0,
            0,
            -1,
            0,
            0,
            "",
            [start["shield"], 0, 0, start["taken"], start["vy"], [], start.get("maxHp")],
        ]
    )
    for j, f in ff:
        s = f["state"]
        if j - 1 in ds:
            q = ds[j - 1]
            d = compact(q)
            d.update(
                {
                    k: q.get(k)
                    for k in ("routes", "risk", "pre_risk_key", "risk_vote", "edge_result")
                }
            )
            if old:
                d["risk_vote"] = "仅离线提示"
                d["risk"] = [
                    dict(
                        uid=who,
                        eta="9–20",
                        floor=round(surface(prev), 3),
                        x=prev["footX"],
                        expected="未知",
                    )
                    for m, who in legacy_alerts(prev, memory)
                    if m == "height_only_surface"
                ]
            if d["risk"]:
                labels.add("risk")
                if j - last_alarm > 14:
                    events.append([j - 1, "risk", d["risk"][0]["eta"]])
                last_alarm = j
            if d["nav"] == "move_probe":
                d["pre_risk_key"] = None
                d["risk_vote"] = "控制恢复确认"
            if d["pre_risk_key"] is not None and d["pre_risk_key"] != q["code"]:
                labels.add("redirect")
                if j - last_change > 10:
                    events.append([j - 1, "redirect", d["risk_vote"]])
                last_change = j
            if d["edge_result"]:
                labels.add("route")
                if d["edge_result"]["failures"] or d["edge_result"]["drop"]:
                    events.append([j - 1, "edge", d["edge_result"]["reason"]])
            if (
                d.get("routes")
                and d["nav"] in ("backtrack", "seek_descent")
                and (not decisions or decisions[-1]["nav"] != d["nav"])
            ):
                events.append([j - 1, "descent", d["nav"]])
                labels.add("route")
            decisions.append(d)
        if not f["transition"]:
            seen.update(s["enemyIds"])
        book = account(prev, s) if old else f["ledger"]
        if book["shield"]:
            events.append([j, "shield", book["shield"]])
            labels.add("ledger")
        if book["overflow"]:
            events.append([j, "excess", book["overflow"]])
            labels.add("ledger")
        los += book["damage"]
        heal += book["heal"]
        absorb += book["shield"]
        over += book["overflow"]
        if book["damage"]:
            last = ", ".join(
                "%s [%s]" % (a["channel"], a["uid"]) for a in book["contacts"] if a["damage"]
            )
            if old:
                events.append([j, "loss", book["damage"]])
        for a in book["contacts"]:
            uid = a["uid"]
            if not a["damage"] or not uid:
                continue
            if uid in damage:
                events.append([j, "repeat", uid])
                labels.add("repeat")
            damage.add(uid)
            if uid not in seen and a["channel"] == "Ranged":
                marks = (marks + [[round(s["footX"], 3), round(s["footY"], 3)]])[-10:]
                if not prev["grounded"] and prev["vy"] < 0:
                    memory[uid].append((s["footX"], s["footY"], surface(s)))
        if f["arrived"]:
            seen = set(s["enemyIds"])
            damage.clear()
            memory.clear()
            marks = []
        frames.append(
            [
                digest_pose(s),
                los,
                heal,
                len(decisions) - 1,
                f["key"],
                f["dealt"],
                last,
                [s["shield"], absorb, over, s["taken"], round(s["vy"], 2), marks, s.get("maxHp")],
            ]
        )
        prev = s
    info = dict(
        phase=p,
        id=t["id"],
        seed=t["seed"],
        room=t["map"],
        arm=t["arm"],
        status=t["status"],
        loss=los,
        hp=prev["hp"],
        tags=sorted(labels),
        n=len(ff),
    )
    brief = [
        {
            k: q.get(k)
            for k in (
                "room",
                "success",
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
        for q in rooms
    ]
    if old:
        brief = [
            dict(
                room=t["map"],
                success=0,
                result="旧版回算",
                loss=los,
                heal=heal,
                reward_grade="按原记录",
                longest_gap="—",
            )
        ]
    payload = dict(
        data=frames,
        d=decisions,
        e=sorted(events, key=lambda a: a[0]),
        err=t.get("error", ""),
        summary=brief,
    )
    return info, base64.b64encode(
        gzip.compress(typed(payload).encode(), compresslevel=3, mtime=0)
    ).decode("ascii")


def examples(dest):
    # Illustrative only. Neither cohort membership nor grading reads this file.
    rows = csvread(dest / "episodes.csv")
    pairs = []
    for ph, kind, idx in [
        ("testseen", None, 0),
        ("safety", None, 9),
        ("blind", None, 21),
        ("blind", None, 8),
        ("chain", "progress", None),
        ("novelchain", "progress", None),
    ]:
        group_rows = [q for q in rows if q["phase"] == ph]
        if idx is not None:
            case = next(v for v in group_rows if int(v["id"]) == idx)
        else:
            case = max(
                group_rows,
                key=lambda v: (
                    int(v["success"]),
                    int(v["second_hit"]),
                    int(v["first"]),
                    int(v["kills"]),
                ),
            )
        pairs.extend((ph, int(q["id"])) for q in group_rows if q["seed"] == case["seed"])
    return pairs


def render(dest, old=False, focus=False):
    catalog = []
    a, b = (PKG / "view56.html").read_text(encoding="utf8").split("/*PAYLOAD*/")
    ids = defaultdict(list)
    ev = defaultdict(list)
    if not old:
        for q in csvread(dest / "rooms.csv"):
            ids[q["phase"], int(q["id"])].append(q)
        for q in csvread(dest / "milestones.csv"):
            ev[q["phase"], int(q["id"])].append(q)
    prefix = "audit" if old else "cases" if focus else "replay"
    selected = examples(dest) if focus else []
    groups = ["legacy"] if old else ["cases"] if focus else read(OUT / "panels.json")
    with (
        (dest / (prefix + ".html")).open("w", encoding="utf8", newline="\n") as handle,
        ProcessPoolExecutor(max_workers=3) as pool,
    ):
        handle.write(a)
        for g in groups:
            subset = (
                [(p, old_trials(p)[i]) for p, i in LEGACY]
                if old
                else [(p, trials(p)[i]) for p, i in selected]
                if focus
                else [(g, t) for t in trials(g)]
            )
            jobs = [(old, p, t, ids[p, t["id"]], ev[p, t["id"]]) for p, t in subset]
            for meta, rawtext in pool.map(pack, jobs):
                if catalog:
                    handle.write(",\n")
                handle.write('"' + rawtext + '"')
                catalog.append(meta)
        handle.write(b.replace("/*LIST*/", typed(catalog)))
    csvout(dest / (prefix + "-index.csv"), catalog)
    print(prefix, len(catalog), sum(q["n"] for q in catalog), "frames", flush=True)


if __name__ == "__main__":
    render(OUT / "results")
    render(OUT / "results", True)
