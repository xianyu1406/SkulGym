"""Retrospective review of actual attempts only. No episode control code."""

from basech import *
from collections import Counter, deque
from inspectch import sample
import math


def analyze(n, i):
    rec = runs(n)[i]
    src = batch(n) / rec["file"]
    assert sha(src) == rec["sha256"]
    out = LOG / "review-cases" / n / str(i)
    out.mkdir(exist_ok=False, parents=True)
    cfg = {q["room"]: q["kind"] for q in rec["regions"]}
    seen = {}
    previous = None
    shots = {}
    last = {}
    history = deque(maxlen=54)
    collisions = []
    moves = []
    boss = []
    transitions = []
    firstseen = {}
    allcasts = Counter()
    allorbs = Counter()
    for t, s, d, e in sample(n, i, None):
        z = cfg.get(s["room"])
        u = e["state"]
        if s["room"] != previous:
            seen = {}
            history.clear()
            last = {}
            previous = s["room"]
        pool = entities(s)
        seen.update({q["uid"]: q["kind"] for q in pool})
        orbs = {p["id"]: p for p in s["orbs"]}
        for uid, q in orbs.items():
            if uid not in shots:
                firstseen[uid] = t
                allorbs[q["name"].split("(")[0]] += 1
            shots[uid] = q
        if z == "mid" and s["chapter"] == "Chapter2":
            for p in orbs.values():
                if "bigshuriken" in p["name"].lower() and (t % 2 == 0 or e["loss"]):
                    moves.append(
                        dict(
                            t=t,
                            uid=p["id"],
                            name=p["name"].split("(")[0],
                            x=round(s["footX"], 4),
                            y=round(s["footY"], 4),
                            sx=round(p["x"], 4),
                            sy=round(p["y"], 4),
                            vx=p["vx"],
                            vy=p["vy"],
                            distance=round(
                                math.hypot(p["x"] - s["footX"], p["y"] - s["footY"] - 0.5), 4
                            ),
                            nav=d["nav"],
                            defense=d.get("defense"),
                            command=e["key"],
                            held=s["held"],
                            motion=s["motionClip"],
                            ready=int(s["dashReady"]),
                            evade=int(s["evasion"]),
                        )
                    )
        if z == "boss" and s["chapter"] == "Chapter2":
            if t == d["t"]:
                boss.append(
                    dict(
                        t=t,
                        px=round(s["footX"], 5),
                        py=round(s["footY"], 5),
                        maxhp=s["maxHp"],
                        hp=s["hp"],
                        dash=int(s["dashReady"]),
                        cd=round(s["dashCd"], 4),
                        protected=int(s["evasion"]),
                        pose=s["motionClip"],
                        action=d["code"],
                        nav=d["nav"],
                        cue=typed(d.get("warning")),
                        targets=typed([(a["kind"], a["clip"], a["age"], a["hp"]) for a in pool]),
                        chest=any(q["category"] == "BossChest" and q["active"] for q in obj(s)),
                    )
                )
            if e["key"] in (6, 7, 8) and e["dash"]:
                transitions.append((t, e["key"], "dash", d["nav"]))
            if u["bossKills"] != s["bossKills"]:
                transitions.append((t + 1, u["bossKills"], "total", ""))
            for h in u["events"]:
                if h["kind"] == "death":
                    transitions.append((t + 1, h["src"], "death", h["clip"]))
        for h in e["ledger"]["contacts"]:
            if not (h["evaded"] or h["absorbed"] or h["damage"]):
                continue
            uid = h["uid"]
            shot = h["shot"]
            matching = next(
                (
                    v
                    for v in u["events"]
                    if v["src"] == uid
                    and v["dst"] == s["playerId"]
                    and v["move"] == h["move"]
                    and v["shot"] == shot
                    and v["kind"] == "health"
                ),
                {},
            )
            p = orbs.get(shot) or shots.get(shot)
            actor = next((a for a in pool if a["uid"] == uid), {})
            row = dict(
                batch=n,
                i=i,
                t=t + 1,
                chapter=s["chapter"],
                room=s["room"],
                scene=s["map"],
                zone=z,
                uid=uid,
                source=seen.get(uid, "unbound"),
                shot=shot,
                projectile=p["name"].split("(")[0] if p else "",
                move=h["move"],
                channel=h["channel"],
                shape=h["shape"],
                pose=actor.get("clip", ""),
                impact_clip=matching.get("clip", ""),
                tag=matching.get("tag", ""),
                prior_hp=s["hp"],
                post_hp=u["hp"],
                amount=h["damage"],
                shield=h["absorbed"],
                avoided=int(h["evaded"]),
                control=e["key"],
                choice=d["code"],
                nav=d["nav"],
                guard=d.get("defense", ""),
                can_dash=int(s["dashReady"]),
                dash_cd=round(s["dashCd"], 3),
                protect=int(s["evasion"]),
                player=s["motionClip"],
                px=s["footX"],
                py=s["footY"],
                sx=p["x"] if p else None,
                sy=p["y"] if p else None,
                eventx=h["event_x"],
                eventy=h["event_y"],
                stamp=h["start"],
            )
            for lag in (4, 8, 12, 20):
                base = next((v for v in reversed(history) if v[0] == t - lag), None)
                row["delta_x" + str(lag)] = round(s["footX"] - base[1], 3) if base else None
                row["delta_y" + str(lag)] = round(s["footY"] - base[2], 3) if base else None
                old = base[-1].get(shot) if base and shot else None

                def spacing(o, x, y):
                    return round(math.hypot(o["x"] - x, o["y"] - y - 0.5), 3)

                row["range" + str(lag)] = spacing(old, base[1], base[2]) if old else None
                row["static" + str(lag)] = (
                    spacing(orbs[shot], base[1], base[2]) if old and shot in orbs else None
                )
            row["now"] = spacing(orbs[shot], s["footX"], s["footY"]) if shot in orbs else None
            collisions.append(row)
        history.append((t, s["footX"], s["footY"], orbs))
    for name, rows in (("contacts", collisions), ("discs", moves), ("boss", boss)):
        if rows:
            csvout(out / (name + ".csv"), rows)
    data = dict(
        source=sha(src),
        cases=len(collisions),
        lost=sum(r["amount"] for r in collisions),
        shield=sum(r["shield"] for r in collisions),
        projectiles=allorbs,
        boss_events=transitions,
        tool=sha(Path(__file__)),
    )
    seal(out / "evidence.json", data)
    print(n, i, data["lost"], rec["loss"], data["shield"], rec["shield"], len(moves), len(boss))


if __name__ == "__main__":
    analyze(sys.argv[1], int(sys.argv[2]))
