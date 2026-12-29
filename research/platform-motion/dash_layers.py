"""Check movement, dash motion and two protection indicators separately.

A Dash animation does not prove a successful dodge. A lack of either
indicator does not prove that no internal protection was granted.
"""
from collections import Counter, defaultdict
from air_handover import read_table
from cooldown_receipts import crosscheck, on, read_access
from joint_evidence import distribution
from threat_stream import bits, require, stream


def direction(mask):
    return (0, -1, 1, 0)[mask & 3]


def frames(play):
    result = []
    end = {}
    for a, b, v, k, o in zip(stream(play / "threat-inputs.bin", end), read_access(play / "availability.bin"),
                           read_table(play / "joint-coverage.tsv"), read_table(play / "key-stages.tsv"),
                           read_table(play / "outcomes.tsv"), strict=True):
        crosscheck(a, b)
        t = a["t"]
        require(int(k["tick"]) == int(v["tick"]) == int(o["tick"]) == t == len(result) and
                int(k["issued"]) == int(v["final"]) == int(o["mask"]) == a["key"], "unmatched trace")
        require(a["room"] == int(k["room"]) == int(v["room"]) == int(o["room"]), "room check")
        action = b["action"]
        result.append(dict(t=t, key=a["key"], held=a["held"], mask=a["sampled"], room=a["room"],
                           graph=int(v["version"]), actor=a["player"], form=v["form"], facing=a["facing"],
                           x=a["x0"], y=a["y0"], action=action, phase=b["phase"], ready=bits(a, "ready"),
                           flag=bits(a, "evading"), immune=bits(a, "invulnerable"), observable=bits(a, "invulnerability_channel"),
                           wall=bits(a, "left") or bits(a, "right"), ground=bits(a, "ground"), metamorph=bits(a, "transformed"),
                           usable=bits(a, "valid"), locked=bits(a, "blocked") or bits(a, "dialog"), taken=a["taken"],
                           cd=b["dash_cd"], guard_age=t-b["before"], recorded=b["after"] == t,
                           alert=bool(a["moving"] & 2), fight=bool(int(o["fought"])), reason=o["reason"],
                           side=direction(a["key"]), previous=direction(a["held"])))
    require(end["n"] == len(result), "journal closure")
    return result


def edge(r):
    return bool(r["key"] & 32 and not r["held"] & 32)


def stop(anchor, old, now):
    if not anchor["usable"] or anchor["mask"] != 262143:
        return "missing_before"
    for k in ("room", "graph", "actor", "form", "metamorph"):
        if anchor[k] != now[k]:
            return k
    if now["mask"] != 262143 or old["key"] != now["held"]:
        return "readback"
    if now["locked"] or not now["usable"]:
        return "unavailable"
    return None


def first(rows, predicate, start=1):
    return next((j for j in range(start, len(rows)) if predicate(rows[j-1], rows[j])), None)


def inspect(sequence, t, horizon=24):
    a = sequence[t]
    require(edge(a), "missing input edge")
    span = [a]
    cause = "window"
    for j in range(t + 1, t + horizon + 1):
        if j >= len(sequence):
            cause = "end"
            break
        b = sequence[j]
        cut = stop(a, span[-1], b)
        if cut:
            cause = cut
            break
        span.append(b)
        if edge(b):
            cause = "replacement"
            break
    entered = first(span, lambda x, y: x["action"] != "Dash" and y["action"] == "Dash")
    restart = first(span, lambda x, y: x["action"] == y["action"] == "Dash" and y["phase"] < x["phase"])
    evasion = first(span, lambda x, y: y["flag"] and not x["flag"])
    invul = first(span, lambda x, y: y["immune"] and not x["immune"])
    onset = min((q for q in (evasion, invul) if q is not None), default=None)
    fresh_motion = min((q for q in (entered, restart) if q is not None), default=None)
    first_quarter = first(span, lambda x, y: abs(y["x"] - a["x"]) >= .25)
    first_unit = first(span, lambda x, y: abs(y["x"] - a["x"]) >= 1.)
    other = first(span, lambda x, y: bool(x["key"] & (16 | 512) & ~x["held"]))
    hit = first(span, lambda x, y: y["taken"] > x["taken"])
    wall = next((i for i, z in enumerate(span) if z["wall"]), None)
    sign = 0 if first_unit is None else 1 if span[first_unit]["x"] > a["x"] else -1
    clean = bool(entered and entered <= 7 and first_unit and first_unit >= entered and
                 all(r["action"] == "Dash" for r in span[entered:first_unit+1]) and
                 all(k is None or k > first_unit for k in (other, hit, wall)) and not a["held"] & 32)
    def seven(q):
        return bool(q and q <= 7)
    return dict(**{k: a[k] for k in ("t", "room", "graph", "form", "facing", "side", "previous", "held", "key",
                "action", "phase", "flag", "immune", "cd", "ready", "ground", "wall", "recorded", "fight",
                "guard_age", "alert", "reason", "x", "y")},
                n=len(span)-1, ack=len(span)>1, reason_end=cause, window=len(span)>7,
                protection_seen=all(q["observable"] for q in span[:8]), first_motion=entered, restart=restart,
                first_guard=onset, first_evasion=evasion, first_immune=invul, first_harm=hit, first_other=other,
                first_wall=wall, first_quarter=first_quarter, first_unit=first_unit,
                move_direction=sign, motion7=seven(fresh_motion), onset7=seven(onset),
                continuous7=bool(len(span)>7 and all(q["action"] == "Dash" for q in span[1:8])),
                protected_before=a["flag"] or a["immune"], unit7=seven(first_unit), accepted7=seven(entered),
                damage7=seven(hit), consistent=clean,
                exposure7=sum(q["flag"] or q["immune"] for q in span[1:8]),
                idle7=sum(q["ready"] and not q["flag"] and not q["immune"] and q["action"] == "Dash" for q in span[1:8]),
                dx={str(k): span[k]["x"]-a["x"] for k in (1, 3, 6, 12, 24) if k < len(span)})


def collect(play):
    r = frames(play)
    return [inspect(r, t) for t, a in enumerate(r) if edge(a)]


def orientation(rows):
    agree = [r for r in rows if r["side"] and r["facing"] and r["facing"] == r["side"]]
    reverse = [r for r in rows if r["side"] and r["facing"] and r["facing"] != r["side"]]
    turn = [r for r in rows if r["previous"] and r["previous"] != r["side"] and r["side"]]
    prior = [r for r in rows if r["previous"] and r["previous"] != r["facing"] and r["facing"]]

    def outcomes(cases):
        moved = [r for r in cases if r["move_direction"]]
        return dict(n=len(cases), measurable=len(moved),
                    follows_facing=sum(r["move_direction"] == r["facing"] for r in moved),
                    follows_held=sum(r["move_direction"] == r["previous"] for r in moved),
                    follows_key=sum(r["move_direction"] == r["side"] for r in moved))
    return dict(all=outcomes(rows), aligned=outcomes(agree), opposite=outcomes(reverse),
                after_reverse=outcomes(turn), prior_facing_differ=outcomes(prior))


def report(rows):
    complete = [r for r in rows if r["window"] and not r["protected_before"]]
    dash = [r for r in complete if r["accepted7"]]
    missing = [r for r in dash if not r["onset7"]]
    clean = [r for r in rows if r["consistent"]]
    group = Counter("motion_guard" if r["motion7"] and r["onset7"] else
                    "motion_only" if r["motion7"] else "guard_only" if r["onset7"] else "neither" for r in complete)
    return dict(n=len(rows), ack=sum(r["ack"] for r in rows), pre=sum(r["protected_before"] for r in rows),
                truncation=dict(Counter(r["reason_end"] for r in rows)), complete_unprotected=len(complete),
                first_dash=sum(r["first_motion"] == 1 for r in complete),
                first_evasion=sum(r["first_evasion"] == 1 for r in complete),
                first_immune=sum(r["first_immune"] == 1 for r in complete),
                seven=dict(group), entered=len(dash), rolled=sum(bool(r["restart"] and r["restart"] <= 7) for r in complete),
                seven_evasion=sum(bool(r["first_evasion"] and r["first_evasion"] <= 7) for r in complete),
                seven_invulnerable=sum(bool(r["first_immune"] and r["first_immune"] <= 7) for r in complete),
                entered_no_guard=len(missing), seen=sum(r["protection_seen"] for r in missing),
                missing_but_moved=sum(r["unit7"] for r in missing), missing_and_hurt=sum(r["damage7"] for r in missing),
                missing_still_ready=sum(r["idle7"] == 7 for r in missing),
                all_directions=orientation(rows), strict_directions=orientation(clean),
                shifts={str(t):distribution([abs(v["dx"][str(t)]) for v in complete if str(t) in v["dx"]])
                        for t in (1, 3, 6, 12, 24)},
                threshold_25=distribution([r["first_quarter"] for r in complete if r["first_quarter"]]),
                threshold_1=distribution([r["first_unit"] for r in complete if r["first_unit"]]))


def strata(rows, by):
    groups = defaultdict(list)
    for r in rows:
        groups[r[by]].append(r)
    return {k: report(x) for k, x in groups.items()}
