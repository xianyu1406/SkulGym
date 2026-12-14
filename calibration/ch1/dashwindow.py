"""Match actual dash onsets and their evasion tails to observed health changes.
No logs are replayed as inputs. Measured results never flow into the live action loop.
"""

from basech import *
from inspectch import sample


def extract(n, i):
    segments = []
    active = None
    impacts = []
    known = {}
    past = -200
    turn = 0
    keytime = -300
    prior = None
    room = None
    for t, b, d, e in sample(n, i, None):
        if e["transition"] or room != b["room"]:
            active = None
            turn = 0
            past = keytime = -300
            known.clear()
            prior = None
            room = b["room"]
            if e["transition"]:
                continue
        s = e["state"]
        if d["t"] == t:
            known.update(dict(zip(b["enemyIds"], b["enemyNames"])))
        direction = e["key"] % 3
        measured = 0 if direction == 0 or e["key"] > 17 else (1 if direction == 2 else -1)
        if e["dash"]:
            active = dict(
                name=n,
                id=i,
                room=b["room"],
                t=t,
                code=e["key"],
                face=b["facing"],
                input=measured,
                started=s["facing"],
                sign_before=turn,
                previous_input=t - keytime,
                previous_dash=t - past,
                clip=b["motionClip"],
                purpose=d["nav"],
                guard=d.get("defense"),
                phase=d.get("task"),
                velocity=round(b["vx"], 3),
                initial=b["footX"],
                last=b["footX"],
                air=not b["grounded"],
                origin=s["footY"],
                ticks=0,
                enabled=0,
                last_evasion=0,
                first_gap=None,
                first_cancel=None,
                post_mode="",
                debit=0,
                blocked=0,
                hit=0,
                near=0,
                first_contact=None,
                t1=0,
                t4=0,
                stacked=t - past <= 24,
                receipt=e["key"] in (6, 7, 8),
                next_command=d["code"],
            )
            past = t
            segments.append(active)
        if active:
            age = t + 1 - active["t"]
            if age <= 24:
                active["ticks"] = age
                active["last"] = s["footX"]
                if s["evasion"]:
                    active["enabled"] += 1
                    active["last_evasion"] = age
                elif active["first_gap"] is None:
                    active["first_gap"] = age
                if s["motionClip"] != "Dash" and active["first_cancel"] is None:
                    active["first_cancel"] = age
                    active["post_mode"] = s["motionClip"]
                if age in (1, 4):
                    active["t" + str(age)] = round(s["footX"] - active["initial"], 4)
                if t == d["t"] and age > 1 and d["code"]:
                    active["next_command"] = d["code"]
            else:
                active = None
        if measured:
            turn = measured
            keytime = t
        for p in e["ledger"]["contacts"]:
            if not p["damage"] and not p["evaded"] and not p["absorbed"]:
                continue
            source = p["uid"]
            direction = p["event_x"] - b["footX"]
            mode = "outside"
            if active:
                active["near"] += 1
                active["hit"] += p["damage"] > 0
                active["blocked"] += bool(p["evaded"])
                active["debit"] += p["damage"]
                if active["first_contact"] is None:
                    active["first_contact"] = age
                if p["evaded"]:
                    mode = "evaded"
                elif (
                    active["first_cancel"] is not None
                    and active["first_cancel"] <= age
                    and age <= 13
                ):
                    mode = "early_end"
                elif age > 13:
                    mode = "expired"
                else:
                    mode = "active"
            impacts.append(
                dict(
                    name=n,
                    id=i,
                    room=b["room"],
                    t=t + 1,
                    mode=mode,
                    age=t + 1 - past,
                    loss=p["damage"],
                    evade=p["evaded"],
                    registered=known.get(source, "other"),
                    channel=p["channel"],
                    pre=b["motionClip"],
                    dash_possible=b["dashReady"],
                    cooldown=round(b["dashCd"] * 42),
                    jump=b["airJumpCount"],
                    ground=b["grounded"],
                    position=round(direction, 2),
                    dash_dir=active["started"] if active else "",
                    phase=d.get("task"),
                    guard=d.get("defense"),
                    nav=d["nav"],
                )
            )
    return segments, impacts


def analyze(tag, names):
    home = LOG / "dash" / tag
    home.mkdir(exist_ok=True, parents=True)
    record = dict(
        code=sha(Path(__file__)),
        source=manifest([batch(k) / "session.json" for k in names]),
        names=names,
    )
    if not (home / "spec.json").exists():
        seal(home / "spec.json", record)
    assert read(home / "spec.json") == record
    for n in names:
        table = home / (n + "-table.json")
        if table.exists():
            continue
        seg = []
        hits = []
        for r in runs(n):
            if r["status"] == "technical":
                continue
            a, b = extract(n, r["id"])
            seg += a
            hits += b
        if seg:
            csvout(home / (n + "-start.csv"), seg)
        if hits:
            csvout(home / (n + "-contact.csv"), hits)
        good = [x for x in seg if abs(x["t4"]) > 0.4 and x["receipt"] and x["phase"] == "fight"]
        allhits = [z for z in hits if z["phase"] == "fight"]
        stats = dict(
            launch=len(seg),
            n=len(good),
            motion=Counter(q["ticks"] for q in good),
            evaded=sum(1 for q in allhits if q["evade"]),
            hp=Counter(),
            last_evade=Counter(),
            match_input=Counter(),
            match_facing=Counter(),
            regular=Counter(),
        )
        for z in allhits:
            stats["hp"][z["mode"]] += z["loss"]
        for q in good:
            real = 1 if q["t4"] > 0 else -1
            if q["input"]:
                stats["match_input"][f"{q['stacked']}/{q['input'] == real}"] += 1
            stats["match_facing"][f"{q['stacked']}/{q['face'] == real}"] += 1
            stats["last_evade"][q["last_evasion"]] += 1
            if q["ticks"] == 24 and not q["first_cancel"]:
                stats["regular"][q["last_evasion"]] += 1
        print(n, {k: v for k, v in stats.items() if k not in ("motion", "last_evade")}, flush=True)
        seal(table, stats)


if __name__ == "__main__":
    analyze(sys.argv[1], sys.argv[2:])
