"""Follow grounded solves up to a switch, and keep outcomes after switches separate.

All effect estimates concern recommendations on identical *past* observations.
Measured motion always belongs to the player's original button sequence.
"""
from collections import Counter
import math
import struct

from air_handover import read_table
from jump_witness import flag, separation, link_event, rise
from movement_stages import records
from observation_packets import MOVEMENT, REQUEST, gate, ground_rows, need, sign


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def walk_speeds(path):
    rows, summary = ground_rows(path)
    data = path.read_bytes()
    pos = 12
    for r in rows:
        length, = struct.unpack_from("<i", data, pos)
        pos += 4
        offset = REQUEST.size + 8
        count, = struct.unpack_from("<i", data, pos + offset)
        walk = offset + 4 + max(count, 0) * 4
        need(-1 <= count <= 256 and walk + 4 < length, "extra trajectory")
        speed, = struct.unpack_from("<f", data, pos + walk)
        need(math.isfinite(speed) and speed > 0, "invalid stride")
        r["walk"] = speed
        pos += length + 32
    return rows, summary


def proposed(route, world, state, dash):
    invalid = dict(raw=None, key=None)
    if not route["valid"]:
        return dict(kind="no_edge", **invalid)
    diff = f32(route["departure"] - world["x"])
    approach = abs(diff) > max(f32(.06), f32(world["walk"] * f32(.66)))
    if approach:
        direction = 1 if diff < 0 else 2
        need(route["key"] in (direction, -2), "wrong approach")
        if int(state["left" if diff < 0 else "right"]):
            return dict(kind="wall", **invalid)
        return dict(kind="approach", raw=direction, key=direction)
    raw = route["key"]
    if raw < 0:
        return dict(kind="unknown", **invalid)
    return dict(kind="follow", raw=raw, key=gate(raw, state, dash))


def response(frames, t):
    start = frames[t]
    if not rise(start):
        return dict(kind="held" if start["key"] & 16 else "no_jump", lag=None, expected=None, matched=None)
    expected = ("drop" if start["key"] & 8 else "ground_jump") if flag(start, "ground") else "air_jump"
    kind, lag, _ = link_event(frames, t)
    return dict(kind=kind, lag=lag if lag >= 0 else None, expected=expected, matched=expected == kind)


def progress(frames, steer, t, start_id, next_id, goal, requests, horizon=120):
    anchor = frames[t]
    first = steer[t]
    actor = int(first["battleActor"]) if int(first["fought"]) else 0
    key_sign = sign(anchor["key"])
    turn = release = back = first_deck = goal_deck = change = recalc = switched = roof = None
    reason = "horizon"
    turns = valid = 0
    harm = before = 0.0
    ground_seen = False
    tlimit = min(len(frames) - t - 1, horizon)
    for j in range(1, tlimit + 1):
        now = frames[t + j]
        prev = frames[t + j - 1]
        cut = separation(anchor, now)
        if not cut and now["version"] != anchor["version"]:
            cut = "graph"
        if not cut and prev["key"] != now["held"]:
            cut = "readback"
        if not cut and now["locked"]:
            cut = "blocked"
        if cut:
            reason = cut
            break
        valid = j
        hazard = now["taken"] - prev["taken"]
        need(hazard >= -1e-4, "damage reset inside movement")
        harm += max(0, hazard)
        if recalc is None and switched is None and change is None:
            before = harm
        support = now["floor"] if flag(now, "ground") else -1
        if support >= 0:
            ground_seen = True
            if support == next_id and first_deck is None:
                first_deck = j
            if support == goal and goal_deck is None:
                goal_deck = j
            if release is not None and back is None and support == start_id:
                back = j
        if release is None and (not flag(now, "ground") or support >= 0 and support != start_id):
            release = j
        if roof is None and now["roof"] and not prev["roof"]:
            roof = j
        # A decision at t+j follows the observation at t+j. An earlier
        # command that first reached a deck now receives that observation.
        marker = steer.get(t + j)
        if recalc is None and t + j in requests:
            recalc = j
        if marker:
            if change is None and int(marker["requested"]) and int(marker["to"]) >= 0 and int(marker["to"]) != goal:
                change = j
            who = int(marker["battleActor"]) if int(marker["fought"]) else 0
            if switched is None and who and actor and who != actor:
                switched = j
        if j < horizon:
            new = sign(now["key"])
            if key_sign and new and key_sign != new:
                turns += 1
                if turn is None:
                    turn = j
            key_sign = new or key_sign
    else:
        if tlimit < horizon:
            reason = "end"
    stop = min(x for x in (recalc, switched, change, valid) if x is not None)
    return dict(observed=valid, reason=reason, next=first_deck, goal=goal_deck, off=release, returned=back,
                floor_seen=ground_seen, roof=roof, first_reversal=turn, reversals=turns, switched=switched,
                goal_changed=change, solve=recalc, control_span=stop,
                initial_reversal=turn is not None and turn < stop, initial_roof=roof is not None and roof <= stop,
                initial_return=back is not None and back <= stop, initial_next=first_deck is not None and first_deck <= stop,
                initial_goal=goal_deck is not None and goal_deck <= stop, harm=harm, initial_harm=before)


def movement_change(r):
    a, b = r["old"], r["new"]
    fields = ("source", "target", "action", "branch", "second", "boost", "delay", "duration",
              "departure", "aim", "x", "lane")
    common = bool(a["valid"] and b["valid"])
    return dict(availability=a["valid"] != b["valid"], comparable=common,
                support=common and a["target"] != b["target"],
                operation=common and a["action"] != b["action"],
                start=common and a["departure"] != b["departure"],
                timing=common and a["duration"] != b["duration"],
                arrival=common and a["x"] != b["x"],
                score=common and a["score"] != b["score"],
                work=a["work"] != b["work"] or a["limit"] != b["limit"],
                move=common and any(a[k] != b[k] for k in fields),
                complete=a["complete"] != b["complete"],
                enabled=bool(a["valid"]), old_down=bool(a["valid"] and a["action"] == 2),
                new_down=bool(b["valid"] and b["action"] == 2))


def assess(play, replay):
    raw, counts = walk_speeds(play / "all-ground.bin")
    frames = records(play)
    need(len(frames) == replay["controls"] and len(raw) == len(replay["platform"]), "replay rows")
    requests = {int(r["tick"]): r for r in read_table(play / "solve-visits.tsv")}
    guided = {int(r["tick"]): r for r in read_table(play / "guide-commands.tsv")}
    need(counts["attempted"] == replay["attempts"] == len(requests), "request population")
    steering = {int(r["tick"]): r for r in read_table(play / "steering.tsv")}
    results = []
    for q, w in zip(replay["platform"], raw, strict=True):
        t = q["tick"]
        obs = steering[t]
        f = frames[t]
        req = requests[t]
        g = guided.get(t)
        need(all(q[k] == w[k] for k in ("tick", "room", "version", "x", "y", "goal")) and
             q["from"] == w["start"] and q["gx"] == w["goalX"] and
             f["room"] == q["room"] and f["version"] == q["version"] and
             int(obs["mask"]) == f["key"] and f["key"] & MOVEMENT == q["observed"] and
             f32(float(obs["x"])) == w["x"] and f32(float(obs["y"])) == w["y"], "source state")
        a, b = [proposed(q[k], w, obs, int(req["lastDash"])) for k in ("old", "new")]
        valid = a["key"] is not None
        both = valid and b["key"] is not None
        shown = a["kind"] == "follow" and g is not None
        if shown:
            need(int(g["age"]) == 0 and int(g["raw"]) == a["raw"] and int(g["after"]) == a["key"] and
                 int(g["source"]) == w["start"] and int(g["target"]) == q["old"]["target"] and
                 int(g["op"]) == q["old"]["action"] and int(g["lastDash"]) == int(req["lastDash"]),
                 "first issued motion")
        elif g is not None:
            need(int(g["age"]) != 0, "unaccounted guided launch")
        known = a["kind"] == "approach" or shown
        obs_match = known and a["key"] == q["observed"]
        contact = response(frames, t)
        follow = progress(frames, steering, t, w["start"], q["old"]["target"] if q["old"]["valid"] else -1,
                          q["goal"], requests)
        view = movement_change(q)
        view.update(old_concrete=valid, both_concrete=both, executed_layer=known,
                    guidance_observed=shown, guidance_missing=a["kind"] == "follow" and g is None,
                    old_gate=bool(valid and a["key"] != a["raw"]), active=obs_match,
                    both_active=both and obs_match, final_changed=known and not obs_match,
                    raw_change=both and a["raw"] != b["raw"], gate_change=both and a["key"] != b["key"],
                    transmissible=both and obs_match and a["key"] != b["key"],
                    down_at_start=bool(q["observed"] & 24 == 24),
                    matched_drop=bool(obs_match and contact["kind"] == "drop"),
                    extra_keys=bool(f["key"] & ~MOVEMENT))
        results.append(dict(t=t, room=q["room"], version=q["version"], form=f["form"], held=f["held"], mask=f["key"],
                            source=w["start"], original=q["old"], revised=q["new"], first=a, other=b,
                            status=view, contact=contact, progress=follow, fought=int(obs["fought"])))
    return results


def summary(rows):
    counts = Counter()
    outcomes = Counter()
    reasons = Counter()
    for v in rows:
        counts["n"] += 1
        for k, val in v["status"].items():
            counts[k] += int(val)
        reasons[v["first"]["kind"]] += 1
        p = v["progress"]
        if not v["status"]["active"]:
            continue
        outcomes["active"] += 1
        outcomes["complete_window"] += int(p["reason"] == "horizon")
        for k in ("next", "goal", "off", "returned", "roof", "first_reversal", "solve", "switched", "goal_changed"):
            outcomes[k] += int(p[k] is not None)
        for k in ("initial_next", "initial_goal", "initial_return", "initial_reversal", "initial_roof"):
            outcomes[k] += int(p[k])
        outcomes["initial_hurt"] += int(p["initial_harm"] > 0)
    return dict(counts=dict(counts), outcomes=dict(outcomes), first=dict(reasons))
