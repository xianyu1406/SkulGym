"""A same-input estimate of whether initial heading errors propagate through the mixed planner."""
from collections import Counter, defaultdict
import struct
from air_handover import read_table
from joint_binary import read_tape, need, take, record, values, motion, HEAD, VALUE, HORIZON
from dash_priority import forecast
from observation_packets import MOVEMENT, sign
from threat_stream import bits, stream

STAGES = "core clearance recovery protect retime resolve instant passage finish spend contact issued".split()
STORED = ("joint", "inc", "attack", "safe")
ROLES = (*STORED, "selected")


def decode(data, sample):
    head = record(data, HEAD, "valid stable selected base calls nominal slow fast", ("valid", "stable"))
    units = sample["units"]
    need(head["valid"] and head["base"] == sample["base"] and
         all(0 <= head[k] < len(units) for k in ("selected", "nominal", "slow", "fast")), "actor ids")
    found = {}
    for k in STORED:
        r = record(data, VALUE, "path actor first window floor clipped risk loss left effort x y cost attackOnly lethal unpriced",
                   ("lethal","unpriced"))
        need(0 <= r["actor"] < len(units) and 1 <= r["first"] <= HORIZON + 1 and 0 <= r["window"] <= HORIZON,
             "outcome identity")
        r["mask"] = motion(r["path"], 0)
        r["id"] = units[r["actor"]]["id"]
        found[k] = r
    need(found["inc"]["actor"] == head["base"] and found["joint"]["actor"] == head["nominal"] and
         head["selected"] in (head["base"], head["nominal"]), "selection")
    return dict(result=head, options=found)


def options(result):
    slot = "inc" if result["result"]["selected"] == result["result"]["base"] else "joint"
    return dict(result["options"], selected=result["options"][slot])


def signal(q):
    b = q["body"]
    prior = sign(q["prior"])
    admitted = bool(b["canDash"] and not b["dashLeft"] and abs(b["facing"]) == 1)
    return admitted, bool(admitted and prior and prior != b["facing"])


def read_branches(path, play):
    n = changed = any_diff = 0
    with path.open("rb") as f:
        need(take(f, 8) == b"SGSIDE01", "format")
        for q in read_tape(play / "joint-inputs.bin"):
            n += 1
            t, room, version, held, base, old, edited, diff = values(f, "7iB")
            need(q["t"] == t and q["geometry"]["room"] == room and q["geometry"]["version"] == version and
                 q["prior"] == held and q["base"] == base and diff in (0,1), "clock")
            permitted, conflict = signal(q)
            need(old == 3 * permitted and edited == 3 * conflict, "one initial candidate per scale")
            changed += conflict
            a, b = decode(f,q), decode(f,q)
            need(a["result"] == q["result"] and a["options"] == q["options"], "unmatched baseline")
            need((a != b) == bool(diff) and (conflict or not diff) and
                 a["result"]["calls"] == b["result"]["calls"], "unexpected branch")
            any_diff += diff
            yield q, b
        need(values(f, "4i") == (-1,n,changed,any_diff) and not f.read(1), "closure")


def applies(key):
    return key >= 0 and bool(key & 32)


def source(r):
    at = next((k for k in STAGES if applies(int(r[k]))), None)
    if at != "core":
        return at or "none"
    nav = applies(int(r["nav"]))
    fight = applies(int(r["fight"]))
    if nav and fight:
        return "both"
    return "navigation" if nav else "fight" if fight else "core"


def movement_frame(q, form, first, event, stages):
    raw = q["key"]
    held = q["held"]
    face = q["facing"]
    already = bool(held & 32)
    head = sign(held)
    direction = sign(raw)
    new = applies(raw) and not already
    need(new == (event is not None), "unlinked physical edge")
    valid = bits(q,"valid") and q["sampled"] == 262143
    changed = bool(head and face and head != face)
    v = dict(form=form, valid=valid, raw=raw, held=held, face=face, heading=changed, pressed=new, full=bits(q,"ground"),
             protection=bits(q,"evading") or bits(q,"invulnerable"), wall=bits(q,"left") or bits(q,"right"),
             already=already, stage=source(stages) if new else None, has_ready=bits(q,"ready"), first=first)
    if new:
        need((event["t"], event["form"], event["facing"], event["held"], event["key"]) ==
             (q["t"], form, face, held, raw), "movement tape")
        y = event["move_direction"]
        forecasts = forecast(head, face, direction)
        v.update(fought=event["fight"], label=y, strict=event["consistent"],
                 original=forecasts["facing"], revised=forecasts["held_facing"],
                 settled=event["n"] == 24, window=event["window"])
    return v


def pulse(t, q, b, masks):
    s, e = options(q), options(b)
    raw = masks["raw"] & MOVEMENT
    eligible, conflict = signal(q)
    old, revised = s["selected"], e["selected"]
    checks = {}
    for k in ROLES:
        prev, now = s[k], e[k]
        checks[k] = dict(old_dash=applies(prev["mask"]), new_dash=applies(now["mask"]),
                         path=prev["path"] != now["path"], actor=prev["id"] != now["id"],
                         position=prev["x"] != now["x"] or prev["y"] != now["y"],
                         score=prev["cost"] != now["cost"], key=prev["mask"] != now["mask"],
                         earlier=now["first"] < prev["first"], later=now["first"] > prev["first"],
                         less=now["risk"] < prev["risk"], more=now["risk"] > prev["risk"],
                         agrees_old=prev["mask"] == raw, agrees_new=now["mask"] == raw)
        if prev != now:
            need(conflict, "not an eligible initial action")
            if prev["path"] == now["path"] and prev["actor"] == now["actor"]:
                need(applies(prev["mask"]), "unchanged non-dash prediction")
    return dict(t=t, eligible=eligible, conflict=conflict, any_change=q["result"] != b["result"] or s != e,
                prior=q["prior"], actual=raw, form=q["form"], actor_changed=old["id"] != revised["id"],
                motion_changed=old["mask"] != revised["mask"], baseline_observed=old["mask"] == raw,
                simulated_observed=revised["mask"] == raw, issued_now=masks["pressed"],
                originally_eligible=applies(old["mask"]), shifted_to_dash=applies(revised["mask"]),
                tests=checks, outcomes=dict(before=s, after=e) if conflict else None)


def run(play, path, real):
    pressed = {u["t"]: u for u in real}
    need(len(pressed) == len(real), "unique dash")
    traces = {q["t"]:(q,b) for q,b in read_branches(path, play)}
    follows = {}
    if (play/"guide-commands.tsv").exists():
        follows = {int(v["tick"]):v for v in read_table(play/"guide-commands.tsv")}
    first_seen = set()
    stages = Counter()
    counts = Counter()
    groups = defaultdict(Counter)
    observed = []
    alerts = []
    roles = {k:Counter() for k in ROLES}
    steering = Counter()
    meta = {}
    for r,g,k in zip(stream(play/"threat-inputs.bin",meta), read_table(play/"joint-coverage.tsv"),
                     read_table(play/"key-stages.tsv"), strict=True):
        t = r["t"]
        need(int(g["tick"]) == int(k["tick"]) == t and int(g["final"]) == int(k["issued"]) == r["key"], "keys")
        event = pressed.pop(t, None)
        v = movement_frame(r,g["form"],g["form"] not in first_seen,event,k)
        counts["controls"] += 1
        counts["conflict"] += v["heading"]
        counts["valid_conflict"] += int(v["heading"] and v["valid"])
        if v["pressed"]:
            first_seen.add(v["form"])
            stages[v["stage"]] += 1
            row = dict(t=t,**v)
            observed.append(row)
            for group in ("all", "initial" if v["first"] else "later", "layer/" + v["stage"]):
                stat = groups[group]
                stat["edges"] += 1
                stat["different"] += v["heading"]
                stat["direction_known"] += int(v["label"] != 0)
                stat["different_known"] += int(v["label"] != 0 and v["heading"])
                stat["strict"] += v["strict"]
                stat["strict_conflict"] += int(v["strict"] and v["heading"])
                stat["corrected"] += int(v["strict"] and v["label"] == v["revised"] != v["original"])
                stat["broken"] += int(v["strict"] and v["label"] == v["original"] != v["revised"])
                for name in ("fought","protection","wall","has_ready"):
                    stat[name] += v[name]
                stat["captured"] += int(t in traces)
                stat["conflict_captured"] += int(t in traces and v["heading"])
        need((t in traces) == bool(int(g["capture"])), "capture inventory")
        if t in traces:
            snapshot, after = traces.pop(t)
            need(snapshot["prior"] == r["held"] and snapshot["body"]["facing"] == r["facing"], "pre-action direction")
            u = pulse(t,snapshot,after,v)
            counts["queries"] += 1
            for name in ("conflict","eligible","any_change","actor_changed","motion_changed","baseline_observed",
                         "simulated_observed","issued_now","originally_eligible","shifted_to_dash"):
                counts["planner_" + name] += u[name]
            counts["conflict_action"] += int(u["conflict"] and u["issued_now"])
            counts["changed_prior_agreed"] += int(u["motion_changed"] and u["baseline_observed"])
            counts["changed_new_agreed"] += int(u["motion_changed"] and u["simulated_observed"])
            counts["changed_and_dash"] += int(u["motion_changed"] and u["issued_now"])
            counts["changed_on_strict"] += int(u["motion_changed"] and u["issued_now"] and v["strict"])
            for role in ROLES:
                roles[role].update(u["tests"][role])
            if u["conflict"]:
                alerts.append(u)
        if t in follows:
            f = follows.pop(t)
            app,after = int(f["raw"]), int(f["after"])
            need(int(f["held"]) == v["held"], "movement restriction")
            steering["followed"] += 1
            steering["age0"] += int(f["age"] == "0")
            steering["first_raw"] += int(f["age"] == "0" and applies(app))
            for name,key in (("raw",app),("after",after),("final",v["raw"])):
                steering[name+"_dash"] += int(applies(key))
                steering[name+"_off_facing"] += int(applies(key) and v["heading"])
    need(not follows and not pressed and not traces and counts["controls"] == meta["n"], "incomplete ledger")
    return dict(traces=dict(counts), observations=observed, directions=alerts, follow=dict(steering),
                origin=dict(stages), physical={k:dict(c) for k,c in groups.items()}, roles={k:dict(c) for k,c in roles.items()})
