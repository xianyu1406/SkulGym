"""Measure first possible and actual request times without crediting hypothetical actions."""
from bisect import bisect_left
from collections import Counter
from statistics import median

from action_outcomes import require


def summarize(v):
    return dict(count=len(v),total=sum(v),median=median(v) if v else None,
                maximum=max(v,default=None),minimum=min(v,default=None))


def actions(timing, sequence, links, controls):
    require(len(sequence) == len(links), "different key count")
    by_t = {v["t"]:v for v in links}
    require(len(by_t)==len(links) and {s["t"] for s in sequence} == set(by_t), "event mismatch")
    known = set(timing["accepted"])
    result = []
    for press in sequence:
        t = press["t"]
        start = by_t[t]
        require(press["original"] == start["status"] and press["object"] == start["object"]
                and start["t"] == t and start["room"] == press["room"], "object binding")
        d = start["deal"]
        delayed = [x for x in timing["eligible"] if x["t"] == t and x["released"]]
        require(len(delayed) == int(t in known), "new approval")
        complete = bool(press["entire"] and start["confirmed"])
        focused = bool(press["object"])
        tap = press["channel"] == "tap"
        include = tap and focused and complete
        flags = {}
        for k, readings in press["changes"].items():
            if readings:
                flags[k]=int(readings[0][0])-t
        status = start["status"]
        entry = delayed[0] if delayed else None
        require(status not in ("different","missed_readback") or not d,"unconfirmed transaction")
        result.append(dict(t=t,room=start["room"],object=press["object"],kind=start["kind"],
                 length=press["pressed"],status=status, ordered=t in known, gate=entry,
                 effects=flags, paid=d["paid"] if d else None, checked_deal=d,
                 methods=[s for _,s in press["calls"]], truncated=press["bound"]!="complete",
                 release=press["release"],room_changed=press["bound"]=="room", read=complete,
                 focus=focused,short=tap,include=include,associated=bool(press["calls"]),
                 absent=bool(include and status!="called"), next_press=press["next_press"],
                 lost=press["inventory"]["first_missing"],retained=press["inventory"]["samples"],
                 next_objects=press["inventory"]["first_new"], changes=press["changes"],
                 previous_clock=start.get("previous_press_end"), pressed_at=start.get("sampled_at"),
                 chosen=controls[t]["reason"]))
    return result


def delays(timing, contacts, records):
    """Count each earlier confirmation once; never assign a new key to two source intervals."""
    issued_at = [s["t"] for s in contacts]
    require(issued_at == sorted(set(issued_at)), "contact order")
    by_previous = {}
    for q in timing["eligible"]:
        if not q["released"]:
            by_previous.setdefault(q["prior"],[]).append(q)
    require(len(by_previous) == timing["offered"], "unique delays")
    used = set()
    out = []
    for prior, blocked in by_previous.items():
        start = blocked[0]
        t = start["t"]
        s = records[t]
        i = bisect_left(issued_at,t)
        candidate = contacts[i] if i<len(contacts) else None
        same_scope = bool(candidate and candidate["room"] == start["room"])
        target = int(s["focus"])
        require(prior < t and int(s["room"]) == start["room"] and target == start["target"], "initial target")
        end = candidate["t"] if same_scope else None
        same = bool(same_scope and target and target==candidate["object"])
        if same_scope:
            require(end not in used and end>=t, "multiple assignments to one action")
            used.add(end)
            seconds = (int(records[end]["at"])-int(s["at"]))/int(s["hz"])
            require(seconds>=0, "time reversal")
        else:
            seconds = None
        stop = end if end is not None else (candidate["t"] if candidate else len(records)-1)
        scope_end = next((j for j in range(t+1,stop+1) if int(records[j]["room"])!=start["room"]),stop+1)
        last = scope_end-1
        left = next((j for j in range(t+1,last+1) if int(records[j]["focus"])!=target),None)
        out.append(dict(prior=prior,t=t,room=start["room"],focus=target,waited=len(blocked),
                 proposed_as=s["name"].split("/")[0], clock=start["choices"]["extra"],
                 seconds=seconds, controls=end-t if end is not None else None,
                 first_change=left, actual=end, object=candidate["object"] if end is not None else None,
                 same=same, later=candidate["status"] if end is not None else None,
                 disposition="same" if same else "changed" if same_scope else "room" if scope_end<=stop else "end",
                 damage=float(records[last]["taken"])-float(s["taken"]),
                 gained=float(records[last]["dealt"])-float(s["dealt"]),
                 observed=last-t, later_debit=candidate["paid"] if same else None))
    return out


def aggregate(contacts, delayed):
    focused = [c for c in contacts if c["include"]]
    matched = [v for v in delayed if v["same"]]
    return dict(actions=len(contacts), long=sum(not c["short"] for c in contacts),
        unconfirmed=sum(not c["read"] for c in contacts), no_focus=sum(not c["focus"] for c in contacts),
        short=len(focused), missing=sum(c["absent"] for c in focused),
        status=dict(Counter(c["status"] for c in focused)),
        by_method=dict(Counter(k for c in focused for k in c["methods"])),
        missing_types=dict(Counter(c["kind"] for c in focused if c["absent"])),
        deals=sum(c["paid"] is not None for c in contacts), payment=sum(c["paid"] or 0 for c in contacts),
        deferred=sum(c["waited"] for c in delayed), sources=len(delayed),
        new_targets=dict(Counter(z["disposition"] for z in delayed)),
        approach=summarize([c["controls"] for c in matched]),
        elapsed=summarize([c["seconds"] for c in matched]),
        first_lost=sum(z["first_change"] is not None for z in delayed),
        subsequent= dict(Counter(z["later"] for z in matched)),
        dropped=sum(z["damage"] for z in delayed), delivered=sum(z["gained"] for z in delayed))


def landmarks(world, records):
    edges = [v for v in world["rooms"] if v["confirmed_transition"]]
    result = []
    for k,v in enumerate(edges):
        t=v["next_room"]
        require(0<t<=len(records) and v["entered"]<t, "room order")
        slot = int(records[0]["hz"])
        # Only report time if we have the first decision at the new room.
        seconds = None if t>=len(records) else (int(records[t]["at"])-int(records[0]["at"]))/slot
        after = next((q for q in world["rooms"] if q["entered"]==t),None)
        require(after is not None, "missing arrival")
        result.append(dict(n=k+1, frame=t, first_gap_seconds=seconds,
                           chapter=after["chapter"], destination=after["map"]))
    return result


def common(episodes):
    require(len(episodes)>1, "comparisons need at least two samples")
    n=min(len(e["waypoints"]) for e in episodes)
    if not n:
        return dict(confirmed=0)
    cities = [v["waypoints"][:n] for v in episodes]
    first = next((i+1 for i,items in enumerate(zip(*cities))
                 if len({(c["chapter"],c["destination"]) for c in items})>1),None)
    return dict(confirmed=n, difference=first, endpoints={v["mode"]:v["waypoints"][n-1] for v in episodes})
