"""Post-mortem, never imported for live action. No observation or score from
a partially finished evaluation is consumed here. Clips are raw-frame indices.
"""

from basech import *
from inspectch import sample
from collections import deque


def exam(n, r, truth):
    i = r["id"]
    base = dict(batch=n, id=i, seed=r["seed"], status=r["status"], complete=int(truth["full"]))
    if r["status"] == "technical":
        return base | dict(reason="记录异常", details=r.get("error", "")), [], []
    room = None
    roster = {}
    recent = deque()
    previous = {}
    launches = Counter()
    attempts = Counter()
    valid_dashes = 0
    shifts = Counter()
    loss = Counter()
    shield = Counter()
    seen_zero = False
    last_combat = None
    last_progress = 0
    visits = {}
    last_room = None
    notes = []
    movements = []
    entered = 0
    charge = -1000
    for t, s, d, e in sample(n, i, None):
        # The runner also flags removal of a dead actor as a transition.
        # Match the lethal contact to the pre-action room before skipping blanks.
        if e["transition"] and not e["ledger"]["contacts"]:
            continue
        if s["room"] != room:
            room = s["room"]
            roster = {}
            previous = {}
            recent.clear()
            visits = {}
            seen_zero = False
            last_progress = entered = t
            charge = -1000
        m = (s["room"], s["map"])
        last_room = m
        roster.update(dict(zip(s["enemyIds"], s["enemyNames"])))
        if (
            e.get("dealt", 0) > 0
            or e.get("deaths")
            or e["heal"] > 0
            or s["items"] != e["state"]["items"]
        ):
            last_progress = t + 1
        if s["grounded"] and not s["blocked"]:
            code = (round(s["footX"] / 1.33), round(s["footY"] * 2))
            if code not in visits:
                visits[code] = t
                last_progress = t
        if s["cleared"] and s["enemyCount"] == 0:
            seen_zero = True
        if t == d["t"]:
            guard = d.get("defense") or "none"
            nav = d.get("nav") or ""
            before = (
                t,
                s["dashReady"],
                s["motionClip"],
                d["code"],
                d.get("impact"),
                d.get("eta") or 0,
                guard,
            )
            recent.append(before)
            shifts[guard] += 1
            attempts[d["task"]] += 1
            if d["base"] != d["code"]:
                launches["different"] += 1
            if 6 <= d["code"] <= 8:
                launches["dash_press"] += 1
            if 12 <= d["code"] <= 14:
                launches["skill_press"] += 1
            if e["key"] == 98 and any(o["popup"] for o in obj(s)):
                launches["interaction"] += 1
            if d.get("flight") and d["flight"]["t"] == t:
                launches["learned_flight" if d["flight"]["learned"] else "rule_flight"] += 1
            if d.get("low") is not None:
                launches["low_output"] += 1
            if d.get("task") == "fight":
                last_combat = t
            if e.get("dash"):
                launches["dash_on_press"] += 1
            movements.append(
                (
                    t,
                    room,
                    round(s["footX"], 2),
                    round(s["footY"], 2),
                    s["enemyCount"],
                    s["cleared"],
                    d["task"],
                    nav,
                    d["code"],
                )
            )
        while recent and recent[0][0] < t - 28:
            recent.popleft()
        if e["dash"]:
            charge = t
            valid_dashes += 1
        for x in e["ledger"]["contacts"]:
            if not (x["damage"] or x["absorbed"] or x["evaded"]):
                continue
            uid = x["uid"]
            origin = roster.get(uid, "未绑定")
            closest = previous.get(uid)
            last = 0 if closest is None else (t - closest)
            old = bool(x["damage"] and closest is not None)
            if x["damage"]:
                previous[uid] = t
            loss[origin] += x["damage"]
            shield[origin] += x["absorbed"]
            active = [p for p in recent if 2 <= t + 1 - p[0] <= 12]
            if x["evaded"]:
                state = "回避回执"
            elif x["absorbed"] and not x["damage"]:
                state = "护盾吸收"
            elif t - charge < 13 and s["motionClip"] != "Dash":
                state = "冲刺已取消"
            elif s["motionClip"] == "Dash" and t - charge >= 13:
                state = "保护已过"
            elif any(v[1] for v in active):
                state = "此前可冲刺"
            elif any(v[2] == "Skill" for v in active):
                state = "施法窗口"
            elif s["dashCd"] > 0:
                state = "冲刺冷却"
            else:
                state = "其他"
            notes.append(
                base
                | dict(
                    room=room,
                    map=s["map"],
                    tick=t + 1,
                    source=origin,
                    uid=uid,
                    channel=x["channel"],
                    loss=x["damage"],
                    shield=x["absorbed"],
                    evaded=int(x["evaded"]),
                    repeated=int(old),
                    gap=last,
                    grounded=s["grounded"],
                    dx=round(x["event_x"] - s["footX"], 2),
                    dy=round(x["event_y"] - s["footY"], 2),
                    x=round(s["footX"], 2),
                    y=round(s["footY"], 2),
                    hp=s["hp"],
                    motion=s["motionClip"],
                    nav=d.get("nav"),
                    defense=d.get("defense"),
                    context=state,
                    elapsed=t + 1 - charge if charge >= 0 else None,
                    antecedent=typed(list(recent)),
                )
            )
    assert last_room
    assert abs(sum(loss.values()) - truth["loss"]) < 1e-4, (n, i, sum(loss.values()), truth["loss"])
    if r["status"] == "dead":
        assert any(z["tick"] == truth["frames"] and z["loss"] > 0 for z in notes)
    final_room, last_name = last_room
    window = [a for a in movements if a[1] == final_room and a[0] >= t - 480]
    verbs = Counter((k[6], k[7]) for k in window)
    charged = [p for p in notes if p["loss"]]
    last_hits = [p for p in charged if p["room"] == final_room]
    strongest = Counter()
    for p in last_hits:
        strongest[(p["source"], p["uid"])] += p["loss"]
    repeated = sum(p["loss"] for p in charged if p["repeated"])
    highest = strongest.most_common(1)
    if truth["full"]:
        cause = "通关"
    elif truth["boss"]:
        cause = (
            "结算或交接"
            if truth["kill"]
            else "关底第二阶段"
            if len(truth["phases"]) >= 2
            else "关底第一阶段"
        )
    elif r["status"] == "dead":
        cause = (
            "同一来源连续受伤"
            if highest
            and highest[0][1] >= 25
            and sum(1 for a in last_hits if a["uid"] == highest[0][0][1]) >= 3
            else "接战死亡"
        )
    elif "timeout" in r["status"]:
        cause = (
            "可交互后未过门"
            if any(k[6] == "exit" for k in window)
            else "零敌后探索停滞"
            if seen_zero
            else "待处理实体或路线停滞"
        )
    else:
        cause = r["status"]
    candidates = []
    if last_hits:
        grouped = defaultdict(list)
        for p in last_hits:
            grouped[p["uid"]].append(p)
        for q in grouped.values():
            candidates.append((sum(k["loss"] for k in q), q[0]["tick"]))
    peak, at = max(candidates, default=(0, max(1, min(last_progress, t - 480))))
    extra = dict(
        reason=cause,
        details=typed(verbs.most_common(3)),
        last_scene=last_name,
        last_room=final_room,
        last_room_duration=t - entered + 1,
        unproductive_tail=t - last_progress,
        dominant_window=max(0, at - 36),
        peak_source_loss=peak,
        last_source=last_hits[-1]["source"] if last_hits else None,
        repeats=repeated,
        unbound=loss["未绑定"],
        total=truth["loss"],
        shield=truth["shield"],
        recovery=truth["heal"],
        dash_commands=launches["dash_press"],
        actual_dash=valid_dashes,
        overrides=launches["different"],
        learned_flight=launches["learned_flight"],
        rule_flight=launches["rule_flight"],
        input_choices=sum(attempts.values()),
        last_combat=last_combat,
        episode_end=truth["frames"],
        steps=typed(dict(attempts)),
    )
    view = []
    for u in movements:
        if (
            not truth["full"]
            and u[1] == final_room
            and (u[0] >= t - 480 or at - 76 <= u[0] <= at + 30)
        ):
            view.append(
                base
                | dict(
                    zip(
                        (
                            "tick",
                            "room",
                            "x",
                            "y",
                            "visible",
                            "cleared",
                            "task",
                            "movement",
                            "code",
                        ),
                        u,
                        strict=True,
                    )
                )
            )
    return base | extra, notes, view


def store(rows, path):
    if not rows:
        return
    columns = list(dict.fromkeys(k for row in rows for k in row))
    csvout(path, [{k: row.get(k) for k in columns} for row in rows])


def main(n):
    out = LOG / "results" / n
    verdict = read(out / "chapter-proof.json")
    assert verdict["registry"] == sha(lockfile(n))
    q = read(lockfile(n))
    data = runs(n)
    facts = read(out / "steps.json")
    assert len(q["plan"]) == len(facts) == len(data) == verdict["total"]
    dest = LOG / "exchanges" / n
    dest.mkdir(exist_ok=False, parents=True)
    lines = []
    symptoms = []
    latest = []
    for i, (trial, truth) in enumerate(zip(data, facts, strict=True)):
        assert trial["id"] == truth["id"] == i and trial["status"] == truth["status"]
        if trial.get("sha256"):
            assert sha(batch(n) / trial["file"]) == trial["sha256"]
        row, a, b = exam(n, trial, truth)
        lines.append(row)
        symptoms.extend(a)
        latest.extend(b)
        print(
            n,
            i,
            row["reason"],
            row.get("last_scene"),
            row.get("dominant_window"),
            row.get("peak_source_loss"),
            flush=True,
        )
    for name, table in [("trials", lines), ("damage", symptoms), ("intervals", latest)]:
        store(table, dest / (name + ".csv"))
    seal(
        dest / "receipt.json",
        dict(
            n=len(data),
            verdict=sha(out / "chapter-proof.json"),
            sha=sha(Path(__file__)),
            classes=Counter(x["reason"] for x in lines),
        ),
    )


if __name__ == "__main__":
    for n in sys.argv[1:]:
        main(n)
