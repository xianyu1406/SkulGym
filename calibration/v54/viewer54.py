"""Streaming geometric viewer generator. Every episode is independently compressed."""

from common54 import *
from navigation54 import gates
import base64


def packet(phase, t):
    f = []
    choices = []
    events = []
    seen = {}
    dead = []
    total = 0
    slot = None
    pos = 0
    tags = set()
    delta = 0
    goal = t.get("goal_tick") or t.get("triple")
    focus = None
    for r in stream(OUT / phase / t["file"]):
        k = r["kind"]
        if k == "decision":
            slot = r["slot"]
            if phase == "A" and slot is not None:
                slot = t["ids"][slot]
            info = dict(
                t=r["t"],
                slot=slot,
                code=r["code"],
                original=r.get("original", r.get("base")),
                brain=r.get("low", r.get("proposed")),
                nav=r.get("nav", "ground"),
                reason=r.get("reason", r.get("protect", "")),
                alert=r.get("eta", r.get("warning", 0)),
                other=r.get("other"),
                blocked=r.get("objective_only", False),
                correction=r.get("protect", ""),
                candidates=r.get("candidates", []),
            )
            if phase == "A" and info["other"] is not None and info["other"] >= 0:
                info["other"] = t["ids"][info["other"]]
            choices.append(info)
            if r.get("held") or r.get("hold"):
                events.append([len(f), "暂缓攻击"])
                tags.add("hold")
            if r.get("switch"):
                events.append([len(f), "换目标"])
                tags.add("switch")
            if info["nav"] in (
                "jump",
                "air_dash",
                "second_jump",
                "drop_request",
                "gate_drop",
                "interact",
            ):
                events.append([len(f), info["nav"]])
                tags.add("nav")
            if slot and seen.get(slot) == "CarleonArcher":
                tags.add("chase")
            if seen.get(slot) == "CarleonRecruit" and any(
                seen.get(a["uid"]) == "CarleonArcher" and a["valid"] for a in info["candidates"]
            ):
                tags.add("defer")
            if info["blocked"]:
                tags.add("budget")
            continue
        if "state" not in r:
            continue
        s = r["state"]
        seen.update(zip(s["enemyIds"], s["enemyNames"]))
        if k in ("spawn", "prep"):
            start = s
            continue
        if k not in ("frame", "arrival"):
            continue
        tick = len(f) + 1
        if not f:
            origin = [start["x"], start["footY"]]
        ent = [
            [
                a["uid"],
                round(a["x"], 3),
                round(a["y"], 3),
                a["hp"],
                int(a["face"]),
                a["clip"],
                round(a["age"], 3),
                round(a["width"], 2),
                round(a["height"], 2),
            ]
            for a in entities(s)
        ]
        orbs = [[o["x"], o["y"], o["vx"], o["vy"]] for o in s["orbs"]]
        hurt = []
        hits = []
        for e in s["events"]:
            if e["kind"] == "health" and e["dst"] == s["playerId"]:
                hurt.append(seen.get(e["src"], "?"))
                if e["evading"]:
                    events.append([tick, "回避接触"])
                    tags.add("evade")
            if e["kind"] == "health" and e["src"] == s["playerId"] and e["amount"] > 0:
                hits.append(e["dst"])
        loss = r.get("loss", 0)
        total += loss
        if phase == "A":
            killed = [t["ids"][j] for j in r["killed"]]
        else:
            killed = r.get("deaths", [])
        dead.extend(killed)
        if loss:
            events.append([tick, "受伤 " + str(loss)])
            tags.add("hurt")
            focus = focus or tick
        if killed:
            events.append([tick, "击杀 " + ",".join(seen.get(j, "?") for j in killed)])
        if slot in hits and seen.get(slot) == "CarleonArcher":
            if "archer" not in tags:
                events.append([tick, "弓箭手命中"])
            tags.add("archer")
        if goal == tick:
            events.append([tick, "指定任务达成"])
        if t.get("entry") == tick:
            events.append([tick, "换房"])
        if not s["enemyCount"] and s["cleared"]:
            tags.add("zero")
        if t.get("exit_confirmed"):
            tags.add("clear")
        if t["status"] in ("technical", "invalid", "dead", "timeout", "binding"):
            tags.add("failure")
        f.append(
            [
                round(s["x"], 3),
                round(s["footY"], 3),
                s["hp"],
                s["facing"],
                int(s["grounded"]),
                s["motionClip"],
                round(s["dashCd"] * 42),
                int(s["evasion"]),
                r["key"],
                total,
                hurt,
                hits,
                ent,
                orbs,
                s["enemyCount"],
                int(s["cleared"]),
                [
                    [
                        round(v["x"], 2),
                        round(v["y"], 2),
                        int(v["active"]),
                        int(v["interactive"]),
                        int(v["popup"]),
                    ]
                    for v in gates(s)
                ],
                s["map"],
                [round(x, 2) for x in s["rays"]],
            ]
        )
    if phase == "C" and goal:
        tags.add("high")
        focus = goal
    if "clear" in tags:
        focus = t.get("interaction", goal)
    if "failure" in tags and not focus:
        focus = len(f)
    item = dict(
        phase=phase,
        id=t["id"],
        name=t["name"],
        arm=t["arm"],
        seed=t["seed"],
        rep=t["rep"],
        status=t["status"],
        tags=sorted(tags),
        n=len(f),
        focus=focus or 1,
    )
    data = dict(
        choices=choices,
        events=events,
        frames=f,
        names=seen,
        targets=t["ids"],
        origin=origin if f else None,
    )
    return item, base64.b64encode(
        gzip.compress(say(data).encode(), compresslevel=3, mtime=0)
    ).decode("ascii")


def render(out, phases):
    template = (ROOT / "calibration/v54/view54.html").read_text(encoding="utf8")
    a, b = template.split("/*TRACES*/")
    tags = []
    with (out / "replay.html").open("w", encoding="utf8", newline="\n") as fp:
        fp.write(a)
        for phase in phases:
            for t in refphase(phase):
                item, raw = packet(phase, t)
                if tags:
                    fp.write(",\n")
                tags.append(item)
                fp.write('"' + raw + '"')
        fp.write(b.replace("/*INDEX*/", say(tags)))
    csvout(out / "replays.csv", tags)
    print("playback", len(tags), sum(t["n"] for t in tags), flush=True)
