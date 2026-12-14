"""Verify action/state histories, never replace trial failures. Counts are per real tick."""

from common54 import *
from pilot54 import Board, weights, manual, DB
from screen54 import roster
from evidence54 import receipt, exit_state, grade
from navigation54 import gates

RANGED = ("CarleonArcher", "ForestKeeper")


def qtile(arr, p=50):
    return round(float(np.percentile(arr, p)), 3) if len(arr) else None


def session(phase):
    lock = OUT / (phase + "-lock.json")
    if lock.exists():
        verify(read(lock)["files"])
    plans = read(OUT / (phase + "-order.json"))
    m = read(OUT / phase / "session.json")
    check(m)
    if lock.exists():
        assert sha(lock) == m["lock"]
    for i, (spec, t) in enumerate(zip(plans, m["trials"], strict=True)):
        assert (
            all(t[k] == v for k, v in spec.items())
            and t["id"] == i
            and sha(OUT / phase / t["file"]) == t["sha256"]
        )
        yield t


def replay(t, phase, net, driver=Board):
    import controls54

    expand = controls54.expand54 if phase in ("R", "H") else expand54
    raw = list(stream(OUT / phase / t["file"]))
    assert raw[0]["kind"] == "spawn"
    s = raw[0]["state"]
    ids = roster(s, t["task"])
    assert (
        s["skull"] == "Skul"
        and not s["items"]
        and not s["rookie"]
        and len(s["traits"]) == 12
        and not any(s["traits"])
        and s["difficulty"] == -1
    )
    assert t["ids"] == ids == raw[0]["ids"] and len(set(ids)) == len(ids)
    origin = s["x"], s["footY"]
    th = (
        np.array(read(CFG / "selected.json")["selected"]["parameters"], np.float32)
        if t["arm"] in ("tuned", "budget")
        else manual()
    )
    board = driver(ids, t["arm"], net, th, t["task"], t["panel"])
    board.register(s)
    prep = []
    frames = []
    decisions = []
    arrival = []
    ended = None
    hit = False
    for r in raw[1:]:
        kind = r["kind"]
        if kind == "decision":
            assert r["t"] == len(frames) + len(arrival) == 4 * len(decisions)
            if r["nav"] in ("neutral", "transition", "interact", "wave_wait") or "gate" in r:
                assert ended is not None
                if r["nav"] == "neutral":
                    assert t["arm"] == "neutral" and r["code"] == 0
                if r["nav"] == "interact":
                    assert s["cleared"] and r["code"] == 98
                    assert any(g["popup"] and g["active"] and g["interactive"] for g in gates(s))
                    assert not s["enemyCount"] or (
                        t.get("claims")
                        and all(o["kind"] == "Unspecified" and o["hp"] >= 2999 for o in entities(s))
                    )
                    assert any(
                        v["state"]["cleared"] and not v["state"]["enemyCount"] for v in frames
                    )
                    assert r["t"] >= t["zero_tick"]
            else:
                d = board.act(s, r["t"])
                assert say(d) == say({k: r[k] for k in d}), (
                    phase,
                    t["id"],
                    r["t"],
                    [(k, str(d[k])[:96], str(r[k])[:96]) for k in d if say(d[k]) != say(r[k])],
                )
            foot = s["footX"]
            dt = 0.0
            decisions.append(r)
            continue
        old = s
        s = r["state"]
        if kind == "arrival":
            assert t["panel"] == "E" and ended
            arrival.append(s)
            continue
        assert old["room"] == s["room"] and old["playerId"] == s["playerId"]
        assert s["frame"] == old["frame"] + 1
        if not t.get("interaction") or len(frames) < t["interaction"]:
            assert s["held"] == wire54(r["key"]) and old["unityFrame"] + 1 == s["unityFrame"]
        board.register(s)
        ev = receipt(old, s, board.seen)
        if kind == "prep":
            assert r["key"] == t["keys"][len(prep)]
            board.history.tick(ev["dash"], s["dashReady"])
            prep.append(s)
            continue
        tick = len(frames) + 1
        assert kind == "frame"
        key = expand(decisions[-1]["code"])[(tick - 1) % 4]
        if ended and t["arm"] == "neutral":
            key = 0
        assert r["key"] == key
        for k in ev:
            assert ev[k] == r[k], (t["id"], tick, k)
        assert abs(ev["loss"] - (s["taken"] - old["taken"])) < 1e-4
        assert not board.dead.intersection(ev["deaths"])
        for u in ev["deaths"]:
            assert any(e["kind"] == "death" and e["src"] == u and e["dead"] for e in s["events"])
            assert any(
                e["kind"] == "health"
                and e["src"] == old["playerId"]
                and e["dst"] == u
                and e["amount"] > 0
                and e["hp"] == 0
                for e in s["events"]
            )
        board.tick(s, ev, tick)
        frames.append(r)
        dt += s["dt"]
        hit = hit or any(u in ids for u, *_ in ev["hits"])
        if ended is None and (hit if t["task"] in ("high", "beyond") else set(ids) <= board.dead):
            ended = tick
            board.after = True
        if tick % 4 == 0:
            board.speed = (s["footX"] - foot) / max(dt, 1e-5)
    if t["status"] not in ("technical", "binding", "invalid"):
        assert len(prep) == len(t["keys"]) and t["goal_tick"] == ended
        assert (
            len(frames) + len(arrival) == t["frames"]
            and sum(r["loss"] for r in frames) == t["loss"]
        )
        if ended:
            assert sum(r["loss"] for r in frames[:ended]) == t["goal_loss"]
            assert frames[ended - 1]["state"]["hp"] > 0 or not t["alive_goal"]
        if t.get("exit_confirmed"):
            assert len(arrival) >= 10 and all(
                r["grounded"] and not r["blocked"] and r["hp"] > 0 for r in arrival[-10:]
            )
            assert (
                arrival[-1]["room"] != raw[0]["state"]["room"]
                or arrival[-1]["map"] != raw[0]["state"]["map"]
            )
    return dict(
        ids=ids,
        initial=prep[-1] if prep else raw[0]["state"],
        frames=frames,
        decisions=decisions,
        arrival=arrival,
        origin=origin,
        types=board.seen,
    )


def measure(t, phase, trace):
    ids = trace["ids"]
    fs = trace["frames"]
    ds = trace["decisions"]
    types = trace["types"]
    name = lambda u: types.get(u, "unknown")
    meta = dict(
        phase=phase,
        id=t["id"],
        name=t["name"],
        group=t["group"],
        seed=t["seed"],
        arm=t["arm"],
        rep=t["rep"],
    )
    n = t.get("goal_tick") or len(fs)
    ok = grade(t)
    ss = trace["initial"]
    hold = ds[0]["slot"] if ds else None
    hits = []
    deaths = []
    contact = []
    choices = []
    signals = []
    pending = Counter()
    earliest = {}
    totals = Counter()
    for j, f in enumerate(fs, 1):
        d = ds[(j - 1) // 4]
        s = f["state"]
        before = len(deaths)
        for u, hp, attack, shot, clip in f["hits"]:
            hits.append((j, u, hp))
            earliest.setdefault(u, j)
            if u == d["slot"]:
                totals["own_hits"] += 1
        for u, hp, move, shot, kind, evaded, immune in f["incoming"]:
            source = (
                "target"
                if u in ids
                else "extra"
                if kind == "Ent"
                else "keeper"
                if kind == "ForestKeeper"
                else "other"
            )
            contact.append(
                meta
                | dict(
                    tick=j,
                    uid=u,
                    kind=kind,
                    move=move,
                    shot=shot,
                    amount=hp,
                    evaded=evaded,
                    immune=immune,
                    stage=before,
                    source=source,
                )
            )
            totals[source] += hp
            if kind == "CarleonArcher":
                totals["archer"] += hp
            if shot:
                totals["projectile_loss"] += hp
        deaths.extend((j, u) for u in f["deaths"] if u in ids)
        totals["post1"] += f["loss"] * (before >= 1)
        totals["post2"] += f["loss"] * (before >= 2)
        totals["miss"] += f["player_cast"] and not f["hits"]
        totals["cast"] += f["player_cast"]
        totals["dash"] += f["dash"]
        totals["damage"] += f["dealt"]
        totals["multi"] += len({u for u, *_ in f["hits"]}) >= 2
        totals["hostile"] += len(f["hostile"])
        totals["contact"] += len(f["incoming"])
        totals["evaded"] += sum(x[5] for x in f["incoming"])
        totals["land"] += bool(s["grounded"]) and not ss["grounded"]
        totals["jumps"] += s["airJumpCount"] > ss["airJumpCount"] or (
            ss["grounded"] and not s["grounded"] and s["vy"] > 5
        )
        if phase in ("D", "E", "R") and (
            s["cleared"]
            or not s["enemyCount"]
            or j == n
            or f["deaths"]
            or j == len(fs)
            or f["key"] == 98
        ):
            signals.append(
                meta
                | dict(tick=j, x=s["x"], y=s["footY"], hp=s["hp"], input=f["key"], **exit_state(s))
            )
        ss = s
    for i, d in enumerate(ds):
        u = d["slot"]
        first = d["t"]
        end = min(first + 32, len(fs))
        if u is None:
            continue
        for later in ds[i + 1 : i + 9]:
            if later["slot"] != u:
                end = min(end, later["t"])
                break
        if end <= first:
            continue
        goalhit = any(first < j <= end and who == u for j, who, _ in hits)
        start = trace["initial"] if not first else fs[first - 1]["state"]
        reached = fs[end - 1]["state"]

        def dist(s):
            return next((math.hypot(q["dx"], q["dy"]) for q in entities(s) if q["uid"] == u), None)

        old = dist(start)
        new = dist(reached)
        wrong = bool(
            old is not None
            and new is not None
            and not goalhit
            and end - first >= 16
            and new > old + 0.2
        )
        loss = sum(v["loss"] for v in fs[first:end])
        switched = bool(d.get("switch"))
        change = bool(d.get("changed"))
        chosen = next(c for c in d["candidates"] if c["uid"] == u)
        choices.append(
            meta
            | dict(
                tick=first,
                uid=u,
                species=name(u),
                goal=u in ids,
                other=d.get("other"),
                score=d["score"],
                diff=d.get("margin"),
                eta=chosen["eta"],
                nav=d["nav"],
                reason=d["reason"],
                base=d["base"],
                code=d["code"],
                low=d["low"],
                switch=switched,
                changed=change,
                defense=d.get("protect"),
                hold=d.get("hold"),
                dx=old,
                after=new,
                wrong=wrong,
                hit=goalhit,
                loss32=loss,
                effective=switched and change and goalhit and loss == 0,
            )
        )
    killed = t.get("kill_order", [])
    third = t.get("goal_tick")
    tail = fs[third : third + 150] if third else []
    after_names = [u for f in tail for u in f["deaths"]]
    gate = t.get("gate_evidence", {})
    if t.get("exit_confirmed"):
        assert gate.get("popup") and gate.get("active") and gate.get("interactive")
        assert t["new_room"] != t["spawn_room"] and t.get("new_map") and t.get("command_observed")
        assert any(x["state"]["held"] == 2048 for x in fs)
        assert any(
            u["room"] == t["new_room"]
            and u["held"] in (1, 2)
            and abs(u["footX"] - v["footX"]) > 0.025
            and not u["blocked"]
            for v, u in zip(trace["arrival"], trace["arrival"][1:])
        )
    m = meta | dict(
        file=t["file"],
        status=t["status"],
        valid=int(ok["valid"]),
        win=int(ok["success"]),
        clean=int(ok["clean"]),
        exit=int(ok["confirmed"]),
        duration=n,
        full=len(fs) + len(trace["arrival"]),
        loss=sum(f["loss"] for f in fs),
        before=sum(f["loss"] for f in fs[:n]),
        prefix=t.get("prefix_loss", 0),
        initial=hold,
        first_class=name(hold),
        first_ranged=int(name(hold) in RANGED),
        first_archer=int(name(hold) == "CarleonArcher"),
        initial_hp=trace["initial"]["hp"],
        start_x=trace["initial"]["x"],
        start_y=trace["initial"]["footY"],
        start_cd=round(trace["initial"]["dashCd"] * 42),
        first_hit=hits[0][0] if hits else None,
        hit_id=hits[0][1] if hits else None,
        hit_class=name(hits[0][1]) if hits else None,
        first_hit_selected=int(bool(hits and hold == hits[0][1])),
        first_kill=deaths[0][0] if deaths else None,
        first_kill_id=deaths[0][1] if deaths else None,
        first_kill_class=name(deaths[0][1]) if deaths else None,
        first_any_kill=name(killed[0]) if killed else None,
        first_archer_hit=next((i for i, u, p in hits if name(u) == "CarleonArcher"), None),
        first_archer_death=next((i for i, u in deaths if name(u) == "CarleonArcher"), None),
        archer_killed_first=int(bool(deaths and name(deaths[0][1]) == "CarleonArcher")),
        archer_hit_first=int(bool(hits and name(hits[0][1]) == "CarleonArcher")),
        selected_hit=earliest.get(hold),
        assignment=ids,
        choices=len(choices),
        goal_deaths=len(deaths),
        all_deaths=len(killed),
        first_target_loss=t.get("goal_loss"),
        switches=sum(q["switch"] for q in choices),
        changed=sum(q["changed"] for q in choices),
        effective=sum(q["effective"] for q in choices),
        wrong=sum(q["wrong"] for q in choices),
        temp=sum(d.get("defensive_change", False) for d in ds),
        defensive_switch=sum(bool(d.get("switch")) and bool(d.get("defensive_change")) for d in ds),
        requests=sum(6 <= d["code"] <= 8 for d in ds),
        warnings=sum(bool(d.get("warning")) for d in ds),
        replan=sum(d.get("reason") == "replan" for d in ds),
        high_visits=sum(d["nav"] in ("jump", "second_jump", "air_attack") for d in ds),
        highest=max([r["state"]["footY"] - trace["initial"]["footY"] for r in fs] or [0]),
        after_ticks=len(tail),
        after_loss=sum(f["loss"] for f in tail),
        after_kills=len(after_names),
        after_damage=sum(f["dealt"] for f in tail),
        after_hit=next((j + 1 for j, f in enumerate(tail) if f["hits"]), None),
        after_inputs=sum(f["key"] != 0 for f in tail),
        after_switch=sum(
            d.get("switch", False) for d in ds if third and third <= d["t"] < third + 150
        ),
        then=t.get("remaining"),
        left=tail[-1]["state"]["enemyCount"] if tail else None,
        final=ss["enemyCount"],
        empty=ss["cleared"],
        gate_pressed=t.get("interaction"),
        zero=t.get("zero_tick"),
        claim=t.get("claims"),
        simultaneous=any(s["signal"] for s in signals),
        gate_count=gate.get("count"),
        room_frame=t.get("room_frame"),
        activated=gate.get("active"),
        popup=gate.get("popup"),
        next_map=t.get("new_map"),
        restored=t.get("recovered"),
        **{
            k: totals[k]
            for k in "target extra keeper other archer projectile_loss post1 post2 miss cast dash damage multi hostile contact evaded land jumps".split()
        },
    )
    return m, choices, contact, signals
