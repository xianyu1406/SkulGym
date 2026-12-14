"""Independent, event-first scoring. Maintain separate room and full-attempt denominators."""

from common55 import *
from progress55 import Wave, available
from evidence54 import receipt
import statistics
import base64
from collections import defaultdict
import itertools

LIVE = (
    tuple(read(OUT / "panels.json"))
    if (OUT / "panels.json").exists()
    else ("D0", "D1", "D2", "D3", "K", "K1", "S1", "T1")
)
FORMAL = ("K", "K1", "S1", "T1")


def ident(phase, t):
    return dict(
        phase=phase, id=t["id"], seed=t["seed"], arm=t["arm"], name=t["name"], start=t["map"]
    )


def key(h):
    return hashlib.sha256(say(h).encode()).hexdigest()[:24]


def geometry(s):
    def f(a):
        return round(a, 3)

    return key(
        [
            f(s["footX"]),
            f(s["footY"]),
            f(s["vx"]),
            f(s["vy"]),
            s["facing"],
            f(s["dashCd"]),
            s["grounded"],
            [f(x) for x in s["rays"]],
            sorted(
                [q["kind"], f(q["dx"]), f(q["dy"]), q["face"], f(q["hp"]), q["clip"], f(q["age"])]
                for q in entities(s)
            ),
        ]
    )


def assess_room(meta, spawn, rows, turns, cutoff, need, final, tables):
    # rows carry only frames owned by this room, including its natural departure.
    wave = Wave()
    seen_names = {}
    deaths = set()
    stall = 0
    stall_at = 0
    anchor = meta["begin"]
    latest = anchor
    wrong_since = None
    raw_last_death = None
    largest = ()
    first_actors = ()
    first_sig = ""
    first_t = None
    lost = healed = 0
    end = spawn
    exited = None
    marker = None
    gold_origin = None
    reward_type = None
    first_coin = None
    weapon = None
    candidate = None
    entered = None
    claimed = None
    before = None
    drop = False
    door = None
    gate_attempts = []
    gate_good = []
    completed = None
    first_zero = None
    first_return = None
    pickup = None
    predicted_item = None
    first_new_item = None
    float_max = 0
    last_death = None
    first_damage = None
    other_drop = 0
    head_offered = False
    bad_items = 0
    volume = Counter()
    positions = set()
    newly = set()
    exposure = Counter()
    contacts_by_source = {}
    reward_obj = None
    issued = None

    def event(j, kind, **terms):
        tables["milestones"].append(meta | dict(t=j, kind=kind) | terms)

    def advance(j):
        nonlocal stall, stall_at, latest
        if j - latest > stall:
            stall = j - latest
            stall_at = latest
        latest = j

    def sense(s, j):
        nonlocal \
            largest, \
            first_actors, \
            first_sig, \
            first_t, \
            first_zero, \
            first_return, \
            completed, \
            drop, \
            float_max, \
            candidate, \
            reward_obj, \
            reward_type, \
            bad_items, \
            wrong_since, \
            head_offered, \
            other_drop
        if wave.observe(s, j, bool(claimed)):
            event(j, wave.kind, count=s["enemyCount"], empty=s["cleared"])
        if first_zero is None and wave.zero is not None:
            first_zero = j
        if first_zero is not None and wave.last_count and first_return is None:
            first_return = j
        if wave.confirmed is not None and completed is None:
            completed = j
        if wave.kind == "engaged":
            roster = tuple(sorted(s["enemyNames"]))
            if len(roster) > len(largest):
                largest = roster
            if roster and first_t is None:
                first_actors = roster
                first_sig = geometry(s)
                first_t = j
            new = set(s["enemyIds"]) - newly
            if new:
                newly.update(new)
                advance(j)
                event(j, "spawn", entities=sorted(new))
            for uid, z in zip(s["enemyIds"], s["enemyNames"]):
                if uid in seen_names and seen_names[uid] != z:
                    raise ValueError("reused actor type")
                seen_names[uid] = z
        else:
            roster = ()
        objs = list(obj(s))
        if wave.zero is not None:
            for o in objs:
                if "/MapReward/" in o["name"] and available(o) and reward_obj is None:
                    reward_obj = j
                    reward_type = o["category"]
                    event(j, "offer", detail=o["name"])
                    advance(j)
            available_drops = [o for o in objs if o["category"] == "DroppedGear" and available(o)]
            float_max = max(float_max, len(available_drops))
            if available_drops and reward_type == "Grave":
                head_offered = True
            if available_drops and reward_type != "Chest":
                other_drop = max(other_drop, len(available_drops))
            if available_drops and reward_type == "Chest" and len(s["items"]) < 9 and not drop:
                drop = True
                candidate = j
                advance(j)
                event(j, "gear_visible", detail=[o["name"] for o in available_drops])
        if s["skull"] != "Skul" or s.get("nextSkull"):
            bad_items += 1
            if wrong_since is None:
                wrong_since = j
                event(j, "character_change", detail=s["skull"])

    sense(spawn, anchor)
    for tick, r in rows:
        state = r["state"]
        delta = r["loss"]
        extra = r["heal"]
        if tick - 1 in turns:
            d = turns[tick - 1]
            task = d["task"]
            # Decisions and actual effects are deliberately recorded separately.
            issued = d
            volume["decisions"] += 1
            volume["interrupts"] += d.get("defense", "none") != "none" and d["base"] != d["code"]
            volume["holds"] += int(d.get("defense") == "hold")
            volume["resumed"] += bool(d.get("return_from") == task)
            volume["replanned"] += bool(d.get("return_from") and d.get("return_from") != task)
            volume["network"] += d.get("low") is not None
            volume["same_key"] += d.get("low") is not None and d["low"] == d["code"]
            volume["nav_over"] += d.get("low") is not None and d["nav"] != "combat"
            volume["intent_changes"] += bool(d.get("changed"))
            volume["unexpected"] += r["key"] != d["code"]
            volume["threat"] += bool(d.get("eta") or d.get("impact"))
            if d.get("landing"):
                x = d["landing"]
                tables["landings"].append(meta | dict(tick=tick - 1, **x))
                volume["failed_landings"] += x["failed"]
                volume["detours"] += x["method"] != "direct"

            if task == "gear" and not predicted_item:
                predicted_item = d["object"]["name"]
                event(tick - 1, "select", detail=predicted_item)
            accepted = bool(
                r["key"] == 98 and state["held"] == 2048 and d.get("object", {}).get("popup")
            )
            if d["code"] == 98:
                event(
                    tick - 1,
                    task + "_input",
                    received=int(accepted),
                    detail=d.get("object", {}).get("name"),
                )
                if task == "reward" and accepted:
                    if claimed is None:
                        claimed = tick - 1
                        gold_origin = end["gold"]
                        before = end["items"]
                        advance(tick - 1)
                elif task == "gear" and accepted:
                    if pickup is None:
                        pickup = tick - 1
                elif task == "exit":
                    gate_attempts.append(tick - 1)
                    gate = any(g["gate"] and g["popup"] and available(g) for g in obj(end))
                    good = bool(
                        accepted
                        and gate
                        and wave.zero is not None
                        and wave.confirmed is not None
                        and end["cleared"]
                    )
                    if good:
                        gate_good.append(tick - 1)
                        door = end
                        advance(tick - 1)
                        marker = wave.zero
            tables["decisions"].append(
                meta
                | dict(
                    t=tick - 1,
                    task=task,
                    mode=d.get("stage"),
                    nav=d["nav"],
                    low=d.get("low"),
                    base=d["base"],
                    key=d["code"],
                    actual=r["key"],
                    defense=d.get("defense"),
                    resume=d.get("return_from"),
                    eta=d.get("eta"),
                    impact=d.get("impact"),
                    slot=d.get("slot"),
                    sub=d.get("other"),
                    n=len(d.get("candidates", [])),
                    selected=d.get("gear"),
                )
            )
        if not r.get("transition") and not state["blocked"] and state["held"] != wire54(r["key"]):
            volume["wire_error"] += 1
        if any(
            ev["kind"] == "death" and ev["dead"] and ev["src"] in seen_names
            for ev in state["events"]
        ):
            raw_last_death = tick
        if r["deaths"]:
            for u in r["deaths"]:
                assert u not in deaths, (meta, tick, u)
                deaths.add(u)
            last_death = tick
            event(tick, "kills", detail=r["deaths"])
        if r["hits"]:
            if first_damage is None:
                first_damage = tick
            advance(tick)
        volume["out"] += r["dealt"]
        volume["dashes"] += int(r["dash"])
        volume["cast"] += int(r["player_cast"])
        volume["empty_cast"] += int(r["player_cast"] and not r["hits"])
        for uid, hp, move, shot, species, evaded, immune in r["incoming"]:
            link = next(
                (
                    e
                    for e in state["events"]
                    if e["kind"] == "health"
                    and e["src"] == uid
                    and e["dst"] == end["playerId"]
                    and e["move"] == move
                    and e["shot"] == shot
                ),
                {},
            )
            last_seen = contacts_by_source.get(uid) if uid else None
            if hp and uid:
                contacts_by_source[uid] = (tick, state["footX"], state["footY"])
            tables["contacts"].append(
                meta
                | dict(
                    t=tick,
                    source=uid,
                    actor=species,
                    move=move,
                    shot=shot,
                    hp=hp,
                    evade=evaded,
                    immune=immune,
                    channel=link.get("key"),
                    shape=link.get("shape"),
                    clip=link.get("clip"),
                    source_x=link.get("x"),
                    source_y=link.get("y"),
                    x=state["footX"],
                    y=state["footY"],
                    grounded=end["grounded"],
                    nav=issued.get("nav") if issued else None,
                    code_override=issued.get("defense") if issued else None,
                    previous_damage=last_seen[0] if last_seen else None,
                    repeated_after=tick - last_seen[0] if last_seen else None,
                    return_distance=round(
                        math.hypot(state["footX"] - last_seen[1], state["footY"] - last_seen[2]), 4
                    )
                    if last_seen
                    else None,
                    dash_cd=round(end["dashCd"] * 42),
                    mode=end["motionClip"],
                    threat=issued.get("eta", 0) if issued else 0,
                    action=r["key"],
                )
            )
            exposure[species] += hp
            volume["contacts"] += 1
            volume["evaded"] += evaded
        lost += delta
        healed += extra
        if delta:
            event(tick, "loss", value=delta)
        if extra:
            event(tick, "healing", value=extra)
        if not r["arrived"] and state["room"] == spawn["room"] and state["map"] == spawn["map"]:
            sense(state, tick)
            if (
                state["grounded"]
                and issued
                and issued["task"] in ("exit", "reward", "gear", "explore", "fight")
            ):
                cell = (round(state["footX"] / 1.5), round(state["footY"]))
                if cell not in positions:
                    positions.add(cell)
                    advance(tick)
            end = state
        else:
            end = state
        if claimed is not None and state["gold"] > gold_origin and first_coin is None:
            first_coin = tick
            event(tick, "gold", value=state["gold"] - gold_origin)
        if pickup is not None and first_new_item is None:
            gain = Counter(state["items"]) - Counter(before or [])
            if gain:
                first_new_item = tick
                weapon = next(iter(gain))
                advance(tick)
                event(tick, "obtained", detail=weapon)
        if r["arrived"]:
            entered = tick
            exited = state
            event(tick, "load", detail=state["map"])
    if rows:
        advance(rows[-1][0])
    j = meta["level"]
    verified = next((q for q in final["restored"] if q["level"] == j), None)
    if verified:
        event(verified["t"], "restored", value=verified["hp"])
        assert exited and entered and door
        tables["transfer"].append(
            meta
            | dict(
                pressed=gate_good[-1],
                arrived=entered,
                ready=verified["t"],
                from_index=spawn["room"],
                destination=exited["map"],
                to_index=exited["room"],
                before_hp=door["hp"],
                loaded_hp=exited["hp"],
                ready_hp=verified["hp"],
                hp_change=exited["hp"] - door["hp"],
                before_gold=door["gold"],
                loaded_gold=exited["gold"],
                ready_gold=verified["gold"],
                delta_gold=exited["gold"] - door["gold"],
                before_items=door["items"],
                loaded_items=exited["items"],
                ready_items=verified["items"],
                inventory_matches=int(door["items"] == exited["items"] == verified["items"]),
                before_cd=door["dashCd"],
                loaded_cd=exited["dashCd"],
                skill1=door["skill1Ready"],
                after_skill1=exited["skill1Ready"],
                skill2=door["skill2Ready"],
                after_skill2=exited["skill2Ready"],
                retained_item=weapon,
                valid_actor=int(not bad_items),
            )
        )
    ok = bool(door and entered and verified and gate_good and marker is not None and not bad_items)
    if ok:
        assert marker <= gate_good[-1] < entered < verified["t"]
        assert exited["room"] != spawn["room"] and exited["map"]
    pre = door if door else end
    hp_exit = pre["hp"] if ok else None
    retained = bool(
        weapon and exited and weapon in exited["items"] and verified and weapon in verified["items"]
    )
    coin = (end["gold"] - gold_origin) if claimed is not None else 0
    cash = bool(reward_type == "GoldReward" and first_coin and coin > 0)
    obtained = bool((weapon and reward_type == "Chest") or cash)
    offer = bool(reward_obj is not None or drop)
    if bad_items:
        grade = "invalid_character"
    elif reward_type == "Grave":
        grade = "skipped_head"
    elif weapon:
        grade = "gear"
    elif cash:
        grade = "gold"
    elif drop:
        grade = "offered_not_taken"
    elif reward_type in ("GoldReward", "Chest"):
        grade = "unconfirmed"
    elif offer:
        grade = "unknown"
    else:
        grade = "not_applicable"
    paid = bool(obtained and ok and (retained or cash and exited["gold"] >= gold_origin + coin))
    last_death = raw_last_death or last_death
    after_kill = sum(r["loss"] for t, r in rows if last_death is not None and t > last_death)
    terminal_enemy = bool(
        last_death is not None
        and (marker is not None or (wave.zero is not None and wave.confirmed is not None))
    )
    loss_after = after_kill if terminal_enemy else 0
    phase = issued["task"] if issued else "setup"
    reason = (
        "ok"
        if ok
        else "hardware"
        if final["status"] in ("technical", "map_mismatch")
        else "dead"
        if end["hp"] <= 0
        else "control"
        if entered
        else "transition"
        if gate_attempts
        else "reward"
        if phase in ("gear", "reward", "opening", "confirm_gold")
        else "exit_route"
        if wave.zero is not None
        else "combat"
        if wave.kind == "engaged"
        else "await_wave"
    )
    if bad_items:
        reason = "character_change"
    if ok:
        tag = "pass"
    elif bad_items:
        tag = "object_classification"
    elif phase == "occluded" or exposure["unknown"] >= lost * 0.5 and lost > 0 and reason == "dead":
        tag = "observability"
    elif volume["wire_error"] or reason in ("transition", "control", "hardware"):
        tag = "execution"
    elif reason == "exit_route" or volume["failed_landings"] >= 2 and stall >= 480:
        tag = "navigation"
    elif reason == "reward":
        tag = "reward"
    else:
        tag = "policy_or_model"
    eligible = reward_type in ("Chest", "GoldReward") or drop
    if stall >= 480:
        event(stall_at, "stall", value=stall)
    if not ok:
        event(cutoff, "failure", detail=reason)
    return meta | dict(
        accepted=1,
        success=int(ok),
        terminal=final["status"],
        result=reason,
        failure=tag,
        start_hp=spawn["hp"],
        end_hp=end["hp"],
        exit_hp=hp_exit,
        hp_per_assignment=hp_exit or 0,
        entry_hp=exited["hp"] if exited else None,
        restored_hp=verified["hp"] if verified else None,
        loss=lost,
        heal=healed,
        unknown=exposure["unknown"],
        post_death_loss=loss_after,
        post_kill_loss=after_kill,
        after_last_valid=int(terminal_enemy),
        frames=cutoff - meta["begin"],
        exit_time=gate_good[-1] - meta["begin"] if ok else None,
        completion=verified["t"] - meta["begin"] if ok else None,
        start_signature=geometry(spawn),
        first_actor=first_t,
        initial_count=spawn["enemyCount"],
        first_actors="+".join(first_actors),
        first_signature=first_sig,
        largest="+".join(largest),
        composition="+".join(sorted(seen_names.values())),
        enemies=len(seen_names),
        kills=len(deaths),
        waves=wave.wave,
        revoked=wave.revoked,
        zero_first=first_zero,
        reappear=first_return,
        zero_final=marker if marker is not None else wave.zero,
        confirmed=completed,
        first_hit=first_damage,
        last_kill=last_death,
        longest_gap=stall,
        stall_at=stall_at,
        stuck=int(stall >= 480),
        died=int(end["hp"] <= 0),
        door_inputs=gate_attempts,
        door_received=gate_good,
        door_tick=gate_good[-1] if gate_good else None,
        loaded=entered,
        restored=verified["t"] if verified else None,
        next_map=exited["map"] if exited else None,
        active_first=spawn["room"],
        active_next=exited["room"] if exited else None,
        eligible=int(eligible),
        skipped_head=int(reward_type == "Grave" and not bad_items),
        dropped_head=int(head_offered),
        other_drops=other_drop,
        raw_exit=int(bool(verified)),
        first_character_change=wrong_since,
        invalid_character=int(bool(bad_items)),
        offer=int(offer),
        offer_at=reward_obj,
        object=reward_type,
        claim=claimed,
        gear_offer=int(drop),
        gear_at=candidate,
        drops=float_max,
        selected=predicted_item,
        gear_input=pickup,
        gear_gain=first_new_item,
        gear=weapon,
        gear_ok=int(weapon is not None),
        retained=int(retained),
        gold_gain_tick=first_coin,
        gold_net=coin,
        coin_ok=int(cash),
        received=int(obtained),
        reward_grade=grade,
        both=int(paid),
        initial_gold=spawn["gold"],
        gate_gold=pre["gold"],
        loaded_gold=exited["gold"] if exited else None,
        start_items=spawn["items"],
        end_items=end["items"],
        start_cd=spawn["dashCd"],
        gate_cd=pre["dashCd"],
        loaded_cd=exited["dashCd"] if exited else None,
        other_skull_frames=bad_items,
        **{
            k: volume[k]
            for k in "decisions interrupts holds resumed replanned network same_key nav_over intent_changes unexpected threat failed_landings detours out dashes cast empty_cast contacts evaded wire_error".split()
        },
    )


def data_for(phase, t):
    location = OUT / phase / t["file"]
    assert sha(location) == t["sha256"]
    s = None
    turns = {}
    frames = []
    for r in stream(location):
        if r["kind"] == "spawn":
            s = r["state"]
        if r["kind"] == "decision":
            turns[r["t"]] = r
        if r["kind"] == "frame":
            frames.append((len(frames) + 1, r))
    return s, turns, frames


def score_one(phase, t, records):
    meta = ident(phase, t)
    s, d, fs = data_for(phase, t)
    assert s is not None and s["map"] == t["map"] and s["seed"] == t["seed"]
    rows = []
    start = 0
    need = t["need"]
    for i in range(1, need + 1):
        segment = [(j, r) for j, r in fs if r["level"] == i]
        if not segment and i > 1:
            break
        stop = segment[-1][0] if segment else start
        row = assess_room(
            meta | dict(level=i, begin=start, room=s["map"]), s, segment, d, stop, need, t, records
        )
        row["accepted"] = int(t["status"] not in ("technical", "map_mismatch"))
        rows.append(row)
        records["rooms"].append(row)
        if not row["loaded"]:
            break
        start = stop
        s = segment[-1][1]["state"]
    v = rows[0]
    other = rows[1] if len(rows) > 1 else None
    total = sum(x["loss"] for x in rows)
    heals = sum(x["heal"] for x in rows)
    if t["status"] not in ("technical", "map_mismatch"):
        assert total == t["loss"] and heals == t["heal"], (phase, t["id"], total, t["loss"])
    gate_count = sum(row["success"] for row in rows)
    if gate_count != t.get("passed", 0):
        print("stricter evidence", phase, t["id"], t.get("passed"), gate_count)
    two = other and bool(other["success"]) and other["first_hit"] is not None and v["success"]
    return meta | dict(
        need=need,
        status=t["status"],
        accepted=v["accepted"],
        length=len(fs),
        first=v["success"],
        first_exit_hp=v["exit_hp"],
        first_end_hp=v["end_hp"],
        second_map=v["next_map"],
        second_visible=int(bool(other and other["enemies"])),
        second_engaged=int(bool(other and other["first_hit"])),
        second_kills=other["kills"] if other else None,
        second_clear=int(bool(other and other["confirmed"] and other["enemies"])),
        second_exit=int(bool(other and other["success"])),
        two=int(bool(two)),
        success=int(v["success"] and (need == 1 or two)),
        loss=total,
        heal=heals,
        hp=t.get("hp"),
        gear=t.get("items"),
        gold=t.get("gold"),
        failure=next((x["result"] for x in rows if not x["success"]), "ok"),
        resource_link=int(
            bool(
                other
                and v["loaded_gold"] == other["initial_gold"]
                and v["entry_hp"] == other["start_hp"]
                and v["end_items"] == other["start_items"]
                and v["loaded_cd"] == other["start_cd"]
            )
        ),
        second_noncombat=int(bool(other and not other["enemies"])),
        sha=t["sha256"],
        file=t["file"],
        error=t.get("error"),
    )


def summary(rows):
    w = [r for r in rows if r["success"]]

    def mean(v):
        return round(float(np.mean(v)), 4) if v else None

    def total(k):
        return sum(r[k] for r in rows)

    def count(k, v):
        return sum(r[k] == v for r in rows)

    n = len(rows)
    return dict(
        n=n,
        **{
            k: total(k)
            for k in (
                "accepted",
                "success",
                "raw_exit",
                "invalid_character",
                "skipped_head",
                "eligible",
                "offer",
                "received",
                "gear_offer",
                "gear_ok",
                "retained",
                "coin_ok",
                "both",
                "died",
                "stuck",
                "loss",
                "heal",
                "post_death_loss",
                "unknown",
                "waves",
                "revoked",
                "interrupts",
                "holds",
                "resumed",
                "replanned",
                "network",
                "same_key",
                "nav_over",
                "empty_cast",
                "cast",
                "intent_changes",
                "dashes",
                "contacts",
                "evaded",
                "wire_error",
                "failed_landings",
                "detours",
                "other_skull_frames",
                "decisions",
            )
        },
        pct=round(100 * len(w) / n, 3),
        mean_hp_exit=mean([r["exit_hp"] for r in w]),
        mean_hp_all=mean([r["end_hp"] for r in rows]),
        mean_exit_zero=mean([r["hp_per_assignment"] for r in rows]),
        mean_loss=mean([r["loss"] for r in rows]),
        mean_heal=mean([r["heal"] for r in rows]),
        median=statistics.median([r["completion"] for r in w]) if w else None,
        p95=round(float(np.percentile([r["completion"] for r in w], 95)), 2) if w else None,
        longest=max(r["longest_gap"] for r in rows),
        unclaimed=count("reward_grade", "offered_not_taken"),
        unconfirmed=count("reward_grade", "unconfirmed"),
        other_reward=count("reward_grade", "unknown"),
        no_offer=count("reward_grade", "not_applicable"),
        geometries=len(set(r["start_signature"] for r in rows)),
        at_spawn=len(set(r["first_signature"] for r in rows)),
        combos=len(set(r["composition"] for r in rows)),
    )


def measures(tab, by):
    return [k | summary(part) for k, part in group(tab, *by)]


def pairs(rows):
    differences = []
    for label, part in group(rows, "phase", "start", "seed"):
        baseline = next((r for r in part if r["arm"] == "near"), None)
        for r in part:
            if not baseline or r == baseline:
                continue
            differences.append(
                label
                | dict(
                    reference=baseline["id"],
                    arm=r["arm"],
                    id=r["id"],
                    matched_start=int(r["start_signature"] == baseline["start_signature"]),
                    same_first=int(r["first_signature"] == baseline["first_signature"]),
                    same_combo=int(r["composition"] == baseline["composition"]),
                    exits=r["success"] - baseline["success"],
                    gain=r["received"] - baseline["received"],
                    joint=r["both"] - baseline["both"],
                    saved=baseline["loss"] - r["loss"],
                    hp=r["hp_per_assignment"] - baseline["hp_per_assignment"],
                    paired_hp=r["exit_hp"] - baseline["exit_hp"]
                    if r["success"] and baseline["success"]
                    else None,
                )
            )
    return differences


def one_worker(job):
    phase, t = job
    part = defaultdict(list)
    ep = score_one(phase, t, part)
    return ep, dict(part)


def aggregate(out, phases=LIVE):
    out.mkdir(exist_ok=True, parents=True)
    tables = defaultdict(list)
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=3) as workers:
        for phase in phases:
            jobs = [(phase, t) for t in trials(phase)]
            for row, part in workers.map(one_worker, jobs):
                for k, v in part.items():
                    tables[k].extend(v)
                tables["episodes"].append(row)
            print(phase, len(tables["episodes"]), len(tables["decisions"]), flush=True)
    base = [x for x in tables["rooms"] if x["level"] == 1]
    dev = [x for x in base if x["phase"] in ("D0", "D1", "D2", "D3")]
    history = csvread(OUT / "previous-seeds.csv")
    for r in tables["rooms"]:
        r["map_exposure"] = (
            "development"
            if r["room"] in {u["room"] for u in dev}
            else "historical_observation"
            if r["room"] in {h["map"] for h in history}
            else "unseen"
        )
        r["first_seen"] = int(r["start_signature"] in {u["start_signature"] for u in dev})
        r["novel_opening"] = int(r["first_signature"] not in {u["first_signature"] for u in dev})
        r["novel_composition"] = int(r["composition"] not in {u["composition"] for u in dev})
        r["novel_peak"] = int(r["largest"] not in {u["largest"] for u in dev})
        r["novel_species"] = "+".join(
            sorted(
                set(r["composition"].split("+"))
                - {q for u in dev for q in u["composition"].split("+")}
            )
        )
    tables["overall"] = measures(base, ["phase", "arm"])
    tables["by-room"] = measures(base, ["phase", "room", "arm"])
    tables["by-generalization"] = measures(
        base, ["phase", "arm", "map_exposure", "novel_composition", "first_seen"]
    )
    tables["paired"] = pairs([x for x in base if x["phase"] in ("K", "K1", "S1")])
    tables["chain"] = [x for x in tables["episodes"] if x["need"] == 2]
    tables["failures"] = [
        x
        for x in tables["rooms"]
        if not x["success"] or x["eligible"] and not x["both"] or x["stuck"]
    ]
    for name, rows in tables.items():
        if rows:
            csvout(out / (name + ".csv"), rows)
    print(
        "summary",
        [
            (r["phase"], r["arm"], r["success"], r["n"], r["loss"], r["mean_hp_exit"])
            for r in tables["overall"]
        ],
    )
    return tables


if __name__ == "__main__":
    aggregate(OUT / "results")
