"""Audit the chain from a body observation to a command and an actual engine response."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import math
import struct

from air_handover import read_table, digest
from joint_binary import read_tape, motion, PATHS
from joint_evidence import distribution
from threat_stream import bits, require, stream, take


HEADER = struct.Struct("<8sq")
SAMPLE = struct.Struct("<16i3f8if2q")
FOOTER = struct.Struct("<i8ifq")
COUNTERS = ("ground_jump", "air_jump", "drop", "unclassified", "land", "fall")
LAUNCH = COUNTERS[:4]
SIGNALS = ("seen ground transformed block bound platform terrain ignore capacity valid legacy").split()
FIELDS = ("t room unity player held key meta capacity used buttons active permit remaining prior "
          "floor deck left right top epoch").split() + list(COUNTERS) + ["kind", "impulse", "read", "emit"]
assert len(FIELDS) == 30 and SAMPLE.size == 128


def flag(frame, name):
    return bool(frame["meta"] & (1 << SIGNALS.index(name)))


def totals(g):
    return {n: g[n] for n in COUNTERS}


def binary(file, closing):
    with Path(file).open("rb") as f:
        magic, hz = HEADER.unpack(take(f, HEADER.size))
        require(magic == b"SGJUMP03" and hz > 0, "movement journal type or timer")
        previous = dict.fromkeys((*COUNTERS, "epoch"), 0)
        elapsed = n = 0
        while True:
            first = take(f, 4)
            if first == b"\xff" * 4:
                v = FOOTER.unpack(take(f, FOOTER.size))
                end = dict(zip(["frames", "epoch", *COUNTERS, "kind", "impulse", "elapsed"], v, strict=True))
                require(end["frames"] == n and not f.read(1) and end["elapsed"] == elapsed, "closing frame or timer")
                require(math.isfinite(end["impulse"]) and all(end[k] >= previous[k] for k in (*COUNTERS, "epoch")), "closing counts")
                closing.update(n=n, hz=hz, seconds=elapsed / hz, totals=totals(end), epochs=end["epoch"],
                               after_last={k: end[k] - previous[k] for k in COUNTERS})
                return
            v = SAMPLE.unpack(first + take(f, SAMPLE.size - 4))
            a = dict(zip(FIELDS, v, strict=True))
            require(all(math.isfinite(x) for x in v) and a["t"] == n, "finite consecutive body")
            require(0 <= a["meta"] < 1 << len(SIGNALS) and 0 <= a["active"] <= a["buttons"], "state flags")
            require(a["read"] >= 0 and a["emit"] >= 0 and 0 <= a["deck"] < 8 and a["floor"] >= -2, "surface or clock")
            require(all(a[k] >= previous[k] for k in (*COUNTERS, "epoch")), "callback counters")
            if a["floor"] >= 0:
                require(flag(a, "ground") and a["right"] >= a["left"], "support")
            if a["permit"] == -1:
                require(a["remaining"] == a["prior"] == -1, "absent proposal")
            else:
                require(a["permit"] in (0, 1) and a["remaining"] >= 0 and a["prior"] >= 0, "candidate")
            elapsed += a["read"] + a["emit"]
            a["us"] = 1.e6 * (a["read"] + a["emit"]) / hz
            previous = a
            n += 1
            yield a


def link(a, y, marker):
    require(a["t"] == y["t"] == int(marker["tick"]) and a["key"] == y["key"] == int(marker["final"]), "actual button")
    require(all(a[k] == y[k] for k in ("room", "unity", "player", "held")), "identity and held")
    if flag(a, "seen"):
        require(a["used"] == y["air"], "air count")
        for left, right in (("ground", "ground"), ("legacy", "jump"), ("transformed", "transformed")):
            require(flag(a, left) == bits(y, right), "inconsistent observation " + left)
    require((a["permit"] >= 0) == bool(int(marker["capture"])), "capture marker")
    a.update(form=marker["form"], version=int(marker["version"]), sampled=y["sampled"],
             x=y["x0"], y=y["y0"], vy=y["vy"], width=y["width"], height=y["height"],
             guard=bits(y, "evading"), locked=bits(y, "blocked") or bits(y, "dialog"),
             roof=bits(y, "ceiling"), wall=bits(y, "left") or bits(y, "right"), taken=y["taken"])


def choices(a, plan):
    b = plan["body"]
    require(a["t"] == plan["t"] and a["form"] == plan["form"] and a["version"] == plan["geometry"]["version"], "solver identity")
    require(plan["prior"] == a["prior"] and flag(a, "seen") and not flag(a, "transformed"), "earlier action")
    ground = flag(a, "ground")
    require((b["floor"] >= 0) == ground, "solver support")
    left = int(ground or a["used"] == 0)
    if flag(a, "capacity") and min(a["capacity"], a["used"]) >= 0:
        left = max(0, a["capacity"] - a["used"])
    require(b["airLeft"] == a["remaining"] == left, "remaining leaps")
    eligible = not (plan["prior"] & 16) and (ground or left > 0)
    require(int(eligible) == a["permit"] == plan["life"]["canJump"], "solver permission")
    drop = eligible and ground and bool(plan["geometry"]["decks"][b["floor"]]["thin"])
    available = []
    for i, (direction, press, after) in enumerate(PATHS):
        if press == 32:
            if not b["canDash"] or b["dashLeft"] > 0 or (not after and b["facing"] != direction):
                continue
        if press == 16 and not eligible or press == 24 and not drop:
            continue
        available.append(i)
    head = plan["result"]
    require(head["valid"] == 1 and len(available) * 3 == head["calls"], "solver enumeration")
    for value in plan["options"].values():
        require(value["path"] in available, "scored unavailable proposal")
    final = plan["options"]["inc" if head["selected"] == head["base"] else "joint"]
    mask = motion(final["path"], 0)
    return dict(n=1, allow=int(eligible), choices=len(available), ground=int(eligible and ground),
                air=int(eligible and not ground), drop=int(drop), forbidden=int(not eligible),
                held_previous=int(bool(a["prior"] & 16)), previous_differs=int(a["prior"] != a["held"]),
                exhausted=int(not ground and left == 0), selected=int(bool(mask & 16)), lower=int(mask & 24 == 24),
                old=int(flag(a, "legacy")), selected_air=int(bool(mask & 16) and not ground),
                issued=int(bool(a["key"] & 16 and not a["held"] & 16)),
                same_first=int((mask & 59) == (a["key"] & 59)))


def rise(a):
    return bool(a["key"] & 16 and not a["held"] & 16)


def separation(a, b):
    if not flag(b, "seen"):
        return "unseen"
    for key in ("room", "epoch", "player", "form"):
        if a[key] != b[key]:
            return key
    if flag(a, "transformed") != flag(b, "transformed"):
        return "transformation"
    if b["sampled"] != 262143:
        return "unreadable"
    return ""


def difference(b, a):
    return {k: b[k] - a[k] for k in LAUNCH if b[k] != a[k]}


def link_event(frames, i, window=6):
    start = frames[i]
    if not flag(start, "seen") or start["sampled"] != 262143:
        return "unseen", -1, None
    for lag in range(1, window + 1):
        j = i + lag
        if j == len(frames):
            return "end", -1, None
        now, prev = frames[j], frames[j - 1]
        cut = separation(start, now)
        if cut:
            return cut, -1, None
        if now["held"] != prev["key"]:
            return "readback", -1, None
        changes = difference(now, prev)
        if changes:
            if sum(changes.values()) != 1:
                return "multiple", lag, None
            return next(iter(changes)), lag, now["impulse"]
        # Events are sampled before the current decision. This later edge
        # can only explain subsequent events.
        if rise(now):
            return "replaced", -1, None
    return "none", -1, None


def flight(frames, i, lag, limit=88):
    start = frames[i]
    launch = frames[i + lag]
    first, left, wait, support, stable = None, False, -1, -1, -1
    roof = wall = again = switched = 0
    returned = None
    next_edge = None
    reason = "horizon"
    duration = 0
    for d in range(1, limit + 1):
        if i + d == len(frames):
            reason = "end"
            break
        r = frames[i + d]
        split = separation(start, r)
        if split or r["held"] != frames[i+d-1]["key"]:
            reason = split or "readback"
            break
        duration = d
        if d >= lag:
            if d > lag and difference(r, frames[i+d-1]):
                again += 1
            if not flag(r, "ground"):
                left = True
            if first is None:
                roof += int(r["roof"])
                wall += int(r["wall"])
                if left and flag(r, "ground"):
                    first = d
                    support = r["floor"]
                    wait = d - lag
                    if start["version"] == r["version"] and min(start["floor"], support) >= 0:
                        returned = start["floor"] == support
                    # A single contact does not imply a stable stop.
                    if r["floor"] >= 0 and i + d + 1 < len(frames):
                        nxt = frames[i+d+1]
                        if not separation(r, nxt) and nxt["held"] == r["key"]:
                            stable = int(flag(nxt, "ground") and r["version"] == nxt["version"] and nxt["floor"] == support)
                    reason = "landed"
                    break
        if rise(r) and next_edge is None:
            next_edge = d
        if (r["key"] & 3) != (start["key"] & 3):
            switched += 1
    return dict(duration=duration, first=first, from_event=wait, airborne=left, reason=reason, same=returned,
                floor=support, stable=stable, roof=roof, wall=wall, later_press=next_edge, later_event=again,
                steer_changes=switched, event_y=launch["y"], observed_ground_event=frames[i+duration]["land"] > start["land"])


def classify(frames, i):
    a = frames[i]
    require(rise(a), "no leading edge")
    ground = flag(a, "ground")
    expect = ("drop" if a["key"] & 8 else "ground_jump") if ground else "air_jump"
    next_row = frames[i+1] if i+1 < len(frames) else None
    kind, lag, power = link_event(frames, i)
    valid = kind in LAUNCH[:3]
    hit = flight(frames, i, lag) if valid else None
    return dict(t=i, room=a["room"], form=a["form"], mask=a["key"], event=kind, lag=lag, power=power,
                sampled=a["sampled"], ground=ground, lock=a["locked"], blocked=flag(a,"block"), bound=flag(a,"bound"),
                enabled=a["active"], buttons=a["buttons"], capacity=a["capacity"], used=a["used"], old=flag(a,"legacy"),
                known=flag(a,"capacity"), transformed=flag(a,"transformed"), start=a["floor"], deck=a["deck"],
                prior_cleared=not a["held"] & 16, mixed=bool(a["key"] & ~27), expecting=expect,
                next_held=bool(next_row and next_row["sampled"] == 262143 and next_row["held"] == a["key"]),
                instant=valid and lag == 1, accepted=valid, expected=valid and expect==kind, followup=hit)


def breakdown(rows, key):
    out=defaultdict(Counter)
    for r in rows:
        c=out[str(key(r))]
        c.update(dict(n=1, next_held=int(r["next_held"]), native=int(r["accepted"]), instant=int(r["instant"]),
                      match=int(r["expected"])))
        c["event_"+r["event"]] += 1
    return {k: dict(v) for k,v in out.items()}


def measures(rows):
    valid = [r for r in rows if r["accepted"]]
    flying = [r["followup"] for r in valid]
    landed = [q for q in flying if q["first"] is not None]
    clean = [q for q in landed if q["later_press"] is None and not q["later_event"]]
    return dict(edges=len(rows), readback=sum(r["next_held"] for r in rows),
            instant=sum(r["instant"] for r in rows), native=len(valid), expected=sum(r["expected"] for r in rows),
            cases=dict(Counter(r["event"] for r in rows)), lags=dict(Counter(str(r["lag"]) for r in valid)),
            by_request=breakdown(rows,lambda r:r["expecting"]),
            by_capacity=breakdown(rows,lambda r:(r["ground"],r["capacity"],r["used"])),
            by_support=breakdown(rows,lambda r:(r["start"]>=0,r["deck"])),
            by_lock=breakdown(rows,lambda r:(r["lock"],r["blocked"],r["bound"])),
            by_control=breakdown(rows,lambda r:(r["transformed"],r["enabled"]>0,r["mixed"])),
            by_form=breakdown(rows,lambda r:r["form"]),
            landed=len(landed),stable=sum(q["stable"]==1 for q in landed),stable_unknown=sum(q["stable"]<0 for q in landed),
            terminal=dict(Counter(q["reason"] for q in flying)),
            ceiling=sum(q["roof"]>0 for q in flying),wall=sum(q["wall"]>0 for q in flying),
            grounded_event=sum(q["observed_ground_event"] for q in landed),
            same=sum(q["same"] is True for q in landed),different=sum(q["same"] is False for q in landed),
            unknown=sum(q["same"] is None for q in landed),next_key=sum(q["later_press"] is not None for q in flying),
            extra_event=sum(bool(q["later_event"]) for q in flying),reversed_input=sum(bool(q["steer_changes"]) for q in flying),
            timing=distribution([q["first"] for q in landed]),single=distribution([q["first"] for q in clean]),
            single_over22=sum(q["first"]>22 for q in clean),single_no_steer=sum(not q["steer_changes"]for q in clean))


def audit_run(play):
    finish={};end={}
    stream_a=binary(play/"jump-events.bin",finish)
    stream_b=stream(play/"threat-inputs.bin",end)
    tape=iter(read_tape(play/"joint-inputs.bin"))
    item=next(tape,None)
    controls=[];capture=Counter();raw=Counter();reported=[]
    for a,state,marker in zip(stream_a,stream_b,read_table(play/"joint-coverage.tsv"),strict=True):
        link(a,state,marker)
        if a["permit"]>=0:
            require(item is not None,"missing decision input")
            capture.update(choices(a,item))
            item=next(tape,None)
        for k in SIGNALS:raw[k]+=int(flag(a,k))
        raw["buttons"]+=int(a["buttons"]>0)
        raw["enabled"]+=int(a["active"]>0)
        raw["continuing"]+=int(bool(a["key"] & a["held"] & 16))
        if controls:
            for k,n in difference(a,controls[-1]).items():
                reported.extend((a["t"],k)for _ in range(n))
        controls.append(a)
    require(item is None and len(controls)==end["n"]==finish["n"],"clock totals")
    edges=[classify(controls,i)for i,a in enumerate(controls)if rise(a)]
    seen=[(r["t"]+r["lag"],r["event"]) for r in edges if r["accepted"]]
    require(len(seen)==len(set(seen))and set(seen).issubset(set(reported)),"duplicate launch")
    extra=[v for v in reported if v not in set(seen)]
    counted=Counter(x[1]for x in reported)
    opening=totals(controls[0])
    require(all(counted[k]+opening[k]+finish["after_last"][k]==finish["totals"][k] for k in LAUNCH),"engine event accounting")
    return dict(header=finish, first=opening, events=dict(counted),unmatched=[list(x)for x in extra],
                access=dict(raw),solver=dict(capture),timing=distribution([a["us"] for a in controls]),
                data=edges,summary=measures(edges),source=digest(play/"jump-events.bin"))
