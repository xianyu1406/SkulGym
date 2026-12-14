"""One-pass scoring from the recorded keys, objects, actors and health receipts.
Failure rows are never filtered from a group. This module cannot invoke a game.
"""

from basech import *
from score55 import geometry
from ledger56 import account
from evidence54 import receipt
from progress55 import Wave, available
from statistics import mean
from concurrent.futures import ProcessPoolExecutor


def mask(k):
    if 12 <= k < 18:
        return (128 if k < 15 else 256) | (k % 3)
    if k >= 10000:
        return k - 10000
    return wire54(k)


def stats(name, t, old=False):
    table = defaultdict(list)
    meta = {k: t.get(k) for k in ("id", "arm", "seed", "name", "need", "status", "panel")} | dict(
        phase=name, room=t.get("map", t.get("expected", "")), sha=t.get("sha256", "")
    )
    if t["status"] in ("map_mismatch", "technical"):
        table["episodes"].append(
            meta
            | dict(
                success=0,
                death=int(t.get("hp", 100) <= 0),
                technical=1,
                error=t.get("error"),
                failure=t["status"],
                weighted=0,
                frames=t.get("frames"),
                start_signature="",
                hp=t.get("hp"),
                loss=t.get("loss"),
                heal=t.get("heal"),
            )
        )
        return table
    f = (PREV / name if old else batch(name)) / t["file"]
    if sha(f) != t["sha256"]:
        raise ValueError(f)
    n = 0
    states = []
    raw = []
    dec = {}
    last = None
    for a in stream(f):
        k = a["kind"]
        if k == "spawn":
            states.append(a["state"])
            initial(states[0])
            assert (
                states[0]["seed"] == t["seed"]
                and states[0]["map"] == t["map"]
                and (not t.get("expected") or t["expected"] == t["map"])
            )
        if k == "decision":
            assert a["t"] == n
            last = a
            dec[n] = a
        if k == "frame":
            assert last is not None
            n += 1
            states.append(a["state"])
            raw.append(a)
    assert n == t["frames"]
    doors = []
    maxlevel = t["need"]
    reached = []
    for level in range(1, maxlevel + 1):
        ix = [i for i, r in enumerate(raw) if r["level"] == level]
        if not ix:
            break
        begin = ix[0]
        term = ix[-1] + 1
        assert ix == list(range(begin, term))
        first = states[begin]
        end = states[term]
        context = meta | dict(level=level, map=first["map"])
        metrics = Counter()
        wave = Wave()
        seen = {}
        allhits = set()
        sites = set()
        progress = begin
        gap = 0
        first_hurt = None
        last_hit = None
        at = begin
        earned = None
        offer = None
        active_kind = None
        claim = None
        door = None
        loaded = None
        trial_sig = None
        valid_goals = []
        inair = False
        landing = []
        last_phase = None
        act = None
        first_foe = None
        progress_marks = []
        flight = None
        provenance = {}
        start_lo = start_hi = None
        last_stable = []

        def step(j, why):
            nonlocal progress, gap
            gap = max(gap, j - progress)
            progress = j
            progress_marks.append((j, why))

        def sense(s, j):
            nonlocal offer, active_kind, trial_sig, first_foe
            if wave.observe(s, j, bool(claim)):
                table["events"].append(context | dict(t=j, event=wave.kind, n=s["enemyCount"]))
            if wave.kind == "engaged":
                if first_foe is None:
                    first_foe = j
                    trial_sig = geometry(s)
                for u, z in zip(s["enemyIds"], s["enemyNames"]):
                    if u not in seen:
                        seen[u] = z
                        step(j, "roster")
                    assert seen[u] == z
            if wave.zero is not None:
                for o in obj(s):
                    if "/MapReward/" in o["name"] and available(o) and offer is None:
                        offer = j
                        active_kind = o["category"]
                        step(j, "offered")

        sense(first, begin)
        for i in ix:
            pre, s = states[i : i + 2]
            r = raw[i]
            j = i + 1
            close = r["transition"]
            if i in dec:
                act = dec[i]
                assert r["key"] == act["code"]
                metrics["decisions"] += 1
                metrics["stalls_input"] += int(act["code"] == 0)
                metrics["dash_commands"] += 6 <= act["code"] <= 8
                metrics["skill_commands"] += 12 <= act["code"] <= 17
                metrics["guard"] += (
                    act.get("defense", "none") != "none"
                    and act["code"] != act["base"]
                    and act["nav"] != "move_probe"
                )
                if act.get("low") is not None:
                    metrics["network"] += 1
                    metrics["match_low"] += int(act["low"] == act["code"])
                if act.get("edge_result"):
                    table["links"].append(context | dict(t=i, details=typed(act["edge_result"])))
                if act["code"] == 98:
                    metrics["interactions"] += 1
                    task = act["task"]
                    ok = s["held"] == 2048 and any(
                        o["popup"] and available(o) and o["name"] == act["object"]["name"]
                        for o in obj(pre)
                    )
                    if (
                        ok
                        and task == "exit"
                        and wave.zero is not None
                        and wave.confirmed is not None
                        and pre["cleared"]
                        and act["object"]["gate"]
                    ):
                        door = i
                        step(i, "exit")
                    if ok and task == "reward" and claim is None:
                        claim = i
                        step(i, "claim")
                    if ok and task == "gear":
                        metrics["pickup"] += 1
                    table["events"].append(context | dict(t=i, event=task, accepted=ok))
            if not close:
                assert pre["room"] == s["room"] == first["room"] and s["map"] == first["map"]
                assert pre["unityFrame"] + 1 == s["unityFrame"] and pre["frame"] + 1 == s["frame"]
                if not s["blocked"]:
                    assert s["held"] == mask(r["key"]), (meta, i)
            a = account(pre, s)
            assert a == r["ledger"] and a["damage"] == r["loss"] and a["heal"] == r["heal"]
            metrics["residual_abs"] += abs(a["residual"])
            for key in ("heal", "shield", "taken", "overflow", "identity", "unmatched", "untied"):
                metrics[key] += a[key]
            metrics["loss"] += a["damage"]
            if s.get("maxHp") != pre.get("maxHp"):
                metrics["cap_linked"] += a["heal"] if s["maxHp"] > pre["maxHp"] else 0
                table["events"].append(
                    context
                    | dict(
                        t=j,
                        event="max_hp",
                        before=pre["maxHp"],
                        after=s["maxHp"],
                        increase=a["heal"],
                    )
                )
            check = receipt(pre, s, seen)
            assert check["hits"] == r["hits"] and check["deaths"] == r["deaths"]
            metrics["dashes"] += int(check["dash"])
            metrics["kills"] += len(check["deaths"])
            metrics["dealt"] += check["dealt"]
            for z in a["contacts"]:
                if z["damage"] > 0:
                    uid = z["uid"]
                    prev = provenance.get(uid) if uid else None
                    fall = not pre["grounded"] and pre["vy"] < 0
                    unknown = uid not in seen and z["channel"] == "Ranged"
                    classification = "first" if not prev else "return" if prev[3] else "continuous"
                    if prev:
                        metrics["repeat"] += z["damage"]
                    if unknown:
                        metrics["unbound"] += z["damage"]
                        if fall:
                            metrics["fall"] += z["damage"]
                        if prev:
                            metrics["repeat_unbound"] += z["damage"]
                    if first_hurt is None:
                        first_hurt = j
                    table["contacts"].append(
                        context
                        | dict(
                            t=j,
                            **z,
                            x=s["footX"],
                            y=s["footY"],
                            vy=pre["vy"],
                            task=act["task"],
                            nav=act["nav"],
                            origin=seen.get(uid, "unbound"),
                            phase_type=classification,
                            prior=prev[0] if prev else None,
                            ground_between=bool(prev and prev[4]),
                            mobile=bool(
                                prev
                                and math.hypot(z["event_x"] - prev[1], z["event_y"] - prev[2])
                                > 0.72
                            ),
                        )
                    )
                    if uid:
                        provenance[uid] = [
                            j,
                            z["event_x"],
                            z["event_y"],
                            False,
                            False,
                            s["footX"],
                            s["footY"],
                        ]
            for val in provenance.values():
                val[3] |= math.hypot(s["footX"] - val[5], s["footY"] - val[6]) > 1.55
                val[4] |= bool(s["grounded"])
            if not close:
                if any(u in seen and hp >= 1 for u, hp, *_ in check["hits"]):
                    valid_goals.append(j)
                if check["hits"]:
                    step(j, "hit")
                    last_hit = j
                if not s["grounded"] and not inair:
                    flight = (i, act["nav"], act.get("path"), pre["footX"], pre["footY"])
                if s["grounded"] and inair:
                    landing.append((flight, j))
                inair = not s["grounded"]
            if not r["arrived"] and s["map"] == first["map"] and s["room"] == first["room"]:
                sense(s, j)
                if s["grounded"] and act["task"] in ("exit", "reward", "gear", "explore", "fight"):
                    tile = (round(s["footX"] / 1.5), round(s["footY"]))
                    if tile not in sites:
                        sites.add(tile)
                        step(j, "ground")
                if s["skull"] != "Skul" or s["nextSkull"]:
                    metrics["character"] += 1
            if claim is not None:
                if active_kind == "GoldReward" and s["gold"] > states[claim]["gold"]:
                    metrics["cash"] = 1
                if metrics["pickup"] and active_kind == "Chest" and earned is None:
                    gear = Counter(s["items"]) - Counter(states[claim]["items"])
                    if gear:
                        earned = next(iter(gear))
                        step(j, "earned")
            if r["arrived"]:
                assert s["room"] != first["room"] and natural(s)
                loaded = j
        gap = max(gap, term - progress)
        ok = False
        ready = None
        response = None
        consecutive = 0
        kept = False
        continuity = False
        if (
            door is not None
            and loaded is not None
            and door - begin < 3800
            and 0 < loaded - door <= 460
        ):
            for j in range(loaded + 1, min(n, loaded + 200) + 1):
                sr = states[j]
                dr = sr["held"] & 3
                if (
                    not sr["blocked"]
                    and sr["dt"] > 0.016
                    and sr["hp"] > 0
                    and sr["room"] == states[loaded]["room"]
                ):
                    consecutive += 1
                    if (
                        dr
                        and sr["held"] == mask(raw[j - 1]["key"])
                        and (sr["footX"] - states[j - 1]["footX"]) * (1 if dr == 2 else -1) > 0.025
                    ):
                        response = j
                else:
                    consecutive = 0
                if consecutive >= 10 and response:
                    ready = j
                    break
            if ready:
                b, f, h = states[door], states[loaded], states[ready]
                continuity = (
                    b["hp"] == f["hp"]
                    and b["gold"] == f["gold"]
                    and b["items"] == f["items"] == h["items"]
                )
                kept = bool(earned and earned in f["items"] and earned in h["items"])
                ok = continuity and metrics["character"] == 0
                table["transfer"].append(
                    context
                    | dict(
                        door=door,
                        loaded=loaded,
                        ready=ready,
                        response=response,
                        next_map=f["map"],
                        hp0=b["hp"],
                        hp1=f["hp"],
                        hp2=h["hp"],
                        bag0=typed(b["items"]),
                        bag1=typed(f["items"]),
                        bag2=typed(h["items"]),
                        gold0=b["gold"],
                        gold1=f["gold"],
                        gold2=h["gold"],
                        natural=continuity,
                    )
                )
        assert (
            abs(metrics["residual_abs"]) < 1e-4
            and metrics["unmatched"] == 0
            and metrics["identity"] == 0
        )
        assert abs(first["hp"] + metrics["heal"] - metrics["loss"] - end["hp"]) < 1e-4
        for a, j in landing:
            start, nav, route, x, y = a
            stop = min(j + 90, door if door is not None else term)
            if stop < j:
                continue
            early = bool(stop < j + 90 and ok)
            losses = sum(x["loss"] for x in raw[j:stop])
            advance = any(
                j < at <= stop and why in ("hit", "claim", "earned", "exit", "ground")
                for at, why in progress_marks
            )
            label = (
                "early_exit"
                if early
                else "dead"
                if states[stop]["hp"] <= 0
                else "unknown"
                if stop < j + 90
                else "safe_progress"
                if advance and losses == 0
                else "loss"
                if losses
                else "no_progress"
            )
            table["landings"].append(
                context
                | dict(
                    start=start,
                    t=j,
                    command=nav,
                    origin=(x, y),
                    actual=(states[j]["footX"], states[j]["footY"]),
                    route=typed(route),
                    observed=stop - j,
                    loss=losses,
                    continued=advance,
                    call=label,
                )
            )
        grade = (
            "skipped"
            if active_kind == "Grave"
            else "obtained"
            if earned or metrics["cash"]
            else "unconfirmed"
            if offer is not None
            else "none"
        )
        fields = "loss heal cap_linked taken shield overflow identity residual_abs repeat repeat_unbound unbound fall kills dealt dashes dash_commands skill_commands guard decisions network match_low stalls_input".split()
        detail = context | dict(
            begin=begin,
            end=term,
            start_signature=geometry(first),
            roster=trial_sig,
            success=int(bool(ok)),
            entry_hp=first["hp"],
            hp=end["hp"],
            exit_hp=states[door]["hp"] if ok else None,
            verified_hit=valid_goals[0] if valid_goals else None,
            last_output=last_hit,
            first_hurt=first_hurt,
            death=int(end["hp"] <= 0),
            stall=int(gap >= 480),
            gap=gap,
            reward=grade,
            item=earned,
            retained=int(kept),
            gate=door,
            loaded=loaded,
            ready=ready,
            active=wave.kind,
            remaining=wave.last_count,
            seen=len(seen),
            foes=typed(sorted(seen.values())),
            **{k: metrics[k] for k in fields},
        )
        reached.append(detail)
        table["rooms"].append(detail)
    a = reached[0]
    last = reached[-1]

    def total(k):
        return sum(r[k] for r in reached)

    assert abs(total("loss") - t["loss"]) < 1e-5 and abs(total("heal") - t["heal"]) < 1e-5
    assert abs(100 - total("loss") + total("heal") - t["hp"]) < 1e-5
    ok = (
        t["status"] == "passed"
        and len(reached) == maxlevel
        and all(v["success"] for v in reached)
        and (maxlevel == 1 or last["verified_hit"] is not None)
    )
    failure = (
        "ok"
        if ok
        else "death"
        if t["hp"] <= 0
        else "continuity"
        if t["status"] == "passed"
        else "exit"
        if last["active"] in ("gate", "quiet")
        else "reward"
        if last["active"] == "reward"
        else "stalled"
        if last["stall"]
        else "combat"
    )
    table["episodes"].append(
        meta
        | dict(
            success=int(ok),
            first=a["success"],
            start_signature=a["start_signature"],
            roster=a["roster"],
            frames=n,
            rooms=len(reached),
            technical=0,
            hp=t["hp"],
            weighted=last["exit_hp"] if ok else 0,
            death=int(t["hp"] <= 0),
            timeout=int("timeout" in t["status"]),
            failure=failure,
            stall=int(total("stall") > 0),
            gap=max(v["gap"] for v in reached),
            rewards=sum(r["reward"] == "obtained" for r in reached),
            miss=sum(r["reward"] == "unconfirmed" for r in reached),
            skips=sum(r["reward"] == "skipped" for r in reached),
            retained=total("retained"),
            **{k: total(k) for k in fields},
        )
    )
    return table


def report(rows):
    def v(k):
        return sum(float(x.get(k) or 0) for x in rows)

    wins = [r for r in rows if int(r["success"])]
    return dict(
        n=len(rows),
        **{
            k: v(k)
            for k in "success death timeout technical first rooms stall loss heal cap_linked shield overflow repeat unbound fall repeat_unbound residual_abs kills rewards skips miss retained decisions network match_low".split()
        },
        measured=sum(r.get("loss") is not None for r in rows),
        mean_loss=round(v("loss") / max(1, v("rooms")), 4),
        hp_success=round(mean(float(r["weighted"]) for r in wins), 4) if wins else None,
        hp_zero=round(v("weighted") / len(rows), 4),
        frames_success=round(mean(int(r["frames"]) for r in wins), 2) if wins else None,
    )


def pairs(rows):
    keys = defaultdict(dict)
    for r in rows:
        keys[r["panel"], r["seed"]][r["arm"]] = r
    out = []
    for (p, k), arms in keys.items():
        if "A" not in arms:
            continue
        a = arms["A"]
        for j, b in arms.items():
            if j == "A":
                continue
            out.append(
                dict(
                    panel=p,
                    seed=k,
                    start=a["room"],
                    arm=j,
                    signature=bool(
                        a["start_signature"] and a["start_signature"] == b["start_signature"]
                    ),
                    roster=bool(a.get("roster") and a.get("roster") == b.get("roster")),
                    A=a["success"],
                    candidate=b["success"],
                    deathA=a["death"],
                    deathB=b["death"],
                    hpA=a["weighted"],
                    hpB=b["weighted"],
                    lossA=a.get("loss"),
                    lossB=b.get("loss"),
                )
            )
    return out


def gates(rows, candidate):
    out = {}
    for field, n, count, each in [
        ("historical", 6, 5, None),
        ("loop", 1, None, None),
        ("fall", 9, 4, 1),
        ("lower", 9, 4, 1),
        ("untrained", 15, 9, 2),
        ("pair", 10, 5, None),
    ]:
        panel = [r for r in rows if r["panel"] == field]
        groupA = [r for r in panel if r["arm"] == "A"]
        chosen = [r for r in panel if r["arm"] == candidate]
        if (
            not chosen
            or len(groupA) != n
            or len(chosen) != n
            or len(set(r["seed"] for r in chosen)) != n
            or {r["seed"] for r in groupA} != {r["seed"] for r in chosen}
        ):
            out[field] = dict(valid=False, passed=False, n=len(chosen))
            continue
        v = report(chosen)
        base = report(groupA)
        kinds = Counter(r["room"] for r in chosen)
        won = Counter(r["room"] for r in chosen if int(r["success"]))
        check_min = (
            each is None
            or len(kinds) == 3
            and min(kinds.values()) == n // 3
            and min(won[a] for a in kinds) >= each
        )
        if field in ("fall", "lower", "historical"):
            from basech import HARD, REST

            assert set(kinds) == {
                k + "(Clone)"
                for k in (HARD[:3] if field == "fall" else HARD[3:] if field == "lower" else REST)
            }
        if field == "historical":
            assert set(r["seed"] for r in chosen) == {
                a[0] for a in read(CFG / "cohorts.json")["regress"]
            }
        passed = bool(
            (count is None or v["success"] >= count)
            and check_min
            and (field != "historical" or v["death"] == 0)
            and (
                field != "pair"
                or (
                    v["death"] <= base["death"]
                    and len(won) >= 2
                    and len(kinds) >= 3
                    and len(set(r["start_signature"] for r in chosen if r["start_signature"])) >= 3
                )
            )
            and (field not in ("untrained", "pair") or v["success"] >= base["success"])
        )
        out[field] = dict(
            valid=True,
            n=n,
            baseline=base,
            candidate=v,
            distribution=dict(kinds),
            wins=dict(won),
            passed=passed,
        )
    out["passed"] = all(x["passed"] for x in out.values())
    return out


def task(row):
    return stats(*row)


def grade(name, out=None):
    out = out or LOG / "results" / name
    if out.exists():
        raise FileExistsError(out)
    lock = read(lockfile(name))
    db = getdata(name)
    assert db["lock"] == sha(lockfile(name))
    idx = db["trials"]
    assert len(idx) == len(lock["plan"])
    for i, (item, rule) in enumerate(zip(idx, lock["plan"], strict=True)):
        assert item["id"] == i and all(item[k] == v for k, v in rule.items())
    block = defaultdict(list)
    with ProcessPoolExecutor(max_workers=3) as pool:
        for data in pool.map(task, [(name, z) for z in idx]):
            for k, v in data.items():
                block[k].extend(v)
    ep = block["episodes"]
    assert len(ep) == len(idx)
    for label, columns in [
        ("summary", ["arm"]),
        ("panel", ["panel", "arm"]),
        ("layouts", ["panel", "arm", "room"]),
    ]:
        block[label] = [k | report(v) for k, v in group(ep, *columns)]
    block["paired"] = pairs(ep)
    out.mkdir(parents=True, exist_ok=False)
    for n, data in block.items():
        if data:
            csvout(out / (n + ".csv"), data)
    if lock["kind"] == "gate":
        write(out / "gate.json", gates(ep, lock["candidate"]))
    for r in block["panel"]:
        print(
            *(
                r[n]
                for n in (
                    "panel",
                    "arm",
                    "n",
                    "success",
                    "death",
                    "timeout",
                    "loss",
                    "heal",
                    "stall",
                    "hp_zero",
                    "kills",
                )
            )
        )
    write(
        out / "evidence.json",
        dict(
            lock=db["lock"],
            session=sha(batch(name) / "session.json"),
            files={p.name: sha(p) for p in out.glob("*.csv")},
        ),
    )


if __name__ == "__main__":
    for label in sys.argv[1:]:
        grade(label)
